#!/usr/bin/env python3
"""
Shift Handover Issue Reporting System (ระบบรายงานปัญหาต่อกะ)
Backend server using Python 3 standard library + SQLite3.
"""

import argparse
import base64
import csv
import io
import json
import mimetypes
import os
import re
import socket
import sqlite3
import uuid
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
DB_PATH = os.path.join(DATA_DIR, "handover.db")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_date TEXT NOT NULL,
                shift TEXT NOT NULL,
                line_name TEXT NOT NULL,
                process_id TEXT NOT NULL,
                process_name TEXT NOT NULL,
                severity TEXT NOT NULL,
                title TEXT DEFAULT '',
                description TEXT NOT NULL,
                action_taken TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                reporter TEXT NOT NULL,
                handover_note TEXT DEFAULT '',
                updated_by TEXT DEFAULT '',
                photos_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_reports_date_shift ON reports (report_date, shift)"
        )
        conn.commit()
    finally:
        conn.close()


def save_base64_photo(data_url: str, report_date: str) -> str:
    """Save a data:image/...;base64,... string to uploads/YYYY-MM-DD/ and return relative URL."""
    match = re.match(r"^data:image/([a-zA-Z0-9+.-]+);base64,(.+)$", data_url, re.DOTALL)
    if not match:
        raise ValueError("Invalid image data URL")
    ext = match.group(1).lower()
    if ext == "jpeg":
        ext = "jpg"
    elif ext not in ("jpg", "png", "webp", "gif"):
        ext = "jpg"
    raw = base64.b64decode(match.group(2))
    day_folder = re.sub(r"[^0-9-]", "", report_date) or datetime.now().strftime("%Y-%m-%d")
    target_dir = os.path.join(UPLOAD_DIR, day_folder)
    os.makedirs(target_dir, exist_ok=True)
    filename = f"{datetime.now().strftime('%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"
    filepath = os.path.join(target_dir, filename)
    with open(filepath, "wb") as f:
        f.write(raw)
    return f"/uploads/{day_folder}/{filename}"


def row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["photos"] = json.loads(d.pop("photos_json", "[]"))
    except Exception:
        d["photos"] = []
    return d


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


class HandoverHandler(BaseHTTPRequestHandler):
    server_version = "HandoverServer/1.0"

    def log_message(self, format: str, *args) -> None:
        # Keep console output concise
        pass

    def _send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        static_routes = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/index.html": ("index.html", "text/html; charset=utf-8"),
            "/manifest.json": ("manifest.json", "application/manifest+json; charset=utf-8"),
            "/sw.js": ("sw.js", "application/javascript; charset=utf-8"),
            "/qr.js": ("qr.js", "application/javascript; charset=utf-8"),
            "/icon-192.png": ("icon-192.png", "image/png"),
            "/icon-512.png": ("icon-512.png", "image/png"),
            "/icon.svg": ("icon.svg", "image/svg+xml"),
        }
        if path in static_routes:
            fname, ctype = static_routes[path]
            self._serve_file(os.path.join(BASE_DIR, fname), ctype)
            return

        if path.startswith("/uploads/"):
            rel = path[len("/uploads/"):].lstrip("/")
            safe_path = os.path.normpath(os.path.join(UPLOAD_DIR, rel))
            if not safe_path.startswith(os.path.abspath(UPLOAD_DIR)) or not os.path.isfile(safe_path):
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            mime, _ = mimetypes.guess_type(safe_path)
            self._serve_file(safe_path, mime or "application/octet-stream")
            return

        if path == "/api/health":
            lan_ip = get_lan_ip()
            port = self.server.server_port
            self._send_json(
                200,
                {
                    "ok": True,
                    "lanIp": lan_ip,
                    "port": port,
                    "lanUrl": f"http://{lan_ip}:{port}",
                    "time": datetime.now().isoformat(),
                },
            )
            return

        if path == "/api/reports":
            qs = parse_qs(parsed.query)
            self._handle_list_reports(qs)
            return

        if path == "/api/analytics":
            qs = parse_qs(parsed.query)
            self._handle_analytics(qs)
            return

        if path == "/api/export":
            qs = parse_qs(parsed.query)
            self._handle_export_csv(qs)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/reports":
            self._handle_create_report()
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        m = re.match(r"^/api/reports/(\d+)$", parsed.path)
        if m:
            self._handle_update_report(int(m.group(1)))
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        m = re.match(r"^/api/reports/(\d+)$", parsed.path)
        if m:
            self._handle_delete_report(int(m.group(1)))
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def _serve_file(self, filepath: str, content_type: str) -> None:
        if not os.path.isfile(filepath):
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        with open(filepath, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _query_reports(self, qs: dict) -> list[dict]:
        clauses = []
        params = []

        date_val = (qs.get("date") or [""])[0].strip()
        if date_val and date_val != "ALL":
            clauses.append("report_date = ?")
            params.append(date_val)

        shift_val = (qs.get("shift") or [""])[0].strip()
        if shift_val and shift_val != "ALL":
            clauses.append("shift = ?")
            params.append(shift_val)

        line_val = (qs.get("line") or [""])[0].strip()
        if line_val and line_val != "ALL":
            clauses.append("line_name = ?")
            params.append(line_val)

        process_val = (qs.get("process_id") or [""])[0].strip()
        if process_val and process_val != "ALL":
            clauses.append("process_id = ?")
            params.append(process_val)

        severity_val = (qs.get("severity") or [""])[0].strip()
        if severity_val and severity_val != "ALL":
            clauses.append("severity = ?")
            params.append(severity_val)

        status_val = (qs.get("status") or [""])[0].strip()
        if status_val and status_val != "ALL":
            clauses.append("status = ?")
            params.append(status_val)

        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM reports {where_sql} ORDER BY report_date DESC, id DESC"

        conn = get_conn()
        try:
            rows = conn.execute(sql, params).fetchall()
            return [row_to_dict(r) for r in rows]
        finally:
            conn.close()

    def _handle_list_reports(self, qs: dict) -> None:
        items = self._query_reports(qs)
        self._send_json(200, {"items": items, "count": len(items)})

    def _handle_analytics(self, qs: dict) -> None:
        try:
            days = int((qs.get("days") or ["7"])[0])
        except ValueError:
            days = 7
        days = max(1, min(days, 90))
        line_val = (qs.get("line") or ["ALL"])[0].strip()

        now = datetime.now()
        if now.hour < 7:
            now = now - timedelta(days=1)
        end_date = now.date()
        start_date = end_date - timedelta(days=days - 1)
        start_str = start_date.strftime("%Y-%m-%d")
        end_str = end_date.strftime("%Y-%m-%d")

        clauses = ["report_date >= ?", "report_date <= ?"]
        params = [start_str, end_str]
        if line_val and line_val != "ALL":
            clauses.append("line_name = ?")
            params.append(line_val)

        conn = get_conn()
        try:
            rows = conn.execute(
                f"SELECT * FROM reports WHERE {' AND '.join(clauses)} ORDER BY report_date DESC, id DESC",
                params,
            ).fetchall()
            items = [row_to_dict(r) for r in rows]
        finally:
            conn.close()

        summary = {
            "total": len(items),
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "handover": 0,
            "pending": 0,
            "monitoring": 0,
            "resolved": 0,
            "auto1": 0,
            "auto2": 0,
            "morning": 0,
            "night": 0,
            "resolveRate": 0.0,
        }

        daily_map = {}
        for i in range(days):
            d_str = (start_date + timedelta(days=i)).strftime("%Y-%m-%d")
            daily_map[d_str] = {"date": d_str, "total": 0, "criticalHigh": 0, "resolved": 0, "open": 0}

        proc_map = {}
        unresolved = []
        sev_weight = {"critical": 5, "high": 4, "medium": 3, "low": 2, "handover": 1}

        for it in items:
            sev = it.get("severity", "medium")
            st = it.get("status", "pending")
            ln = it.get("line_name", "")
            sh = it.get("shift", "")
            dt = it.get("report_date", "")
            is_closed = st in ("resolved", "done")

            if sev in summary:
                summary[sev] += 1
            if is_closed:
                summary["resolved"] += 1
            elif st in summary:
                summary[st] += 1
            if ln == "Automation 1":
                summary["auto1"] += 1
            elif ln == "Automation 2":
                summary["auto2"] += 1
            if sh == "MORNING":
                summary["morning"] += 1
            elif sh == "NIGHT":
                summary["night"] += 1

            if dt in daily_map:
                dm = daily_map[dt]
                dm["total"] += 1
                if sev in ("critical", "high"):
                    dm["criticalHigh"] += 1
                if is_closed:
                    dm["resolved"] += 1
                else:
                    dm["open"] += 1

            pid = it.get("process_id", "")
            if pid not in proc_map:
                proc_map[pid] = {
                    "process_id": pid,
                    "process_name": it.get("process_name", pid),
                    "line_name": ln,
                    "total": 0,
                    "criticalHigh": 0,
                    "openCount": 0,
                }
            pm = proc_map[pid]
            pm["total"] += 1
            if sev in ("critical", "high"):
                pm["criticalHigh"] += 1
            if not is_closed:
                pm["openCount"] += 1

            if not is_closed:
                unresolved.append(it)

        if summary["total"] > 0:
            summary["resolveRate"] = round((summary["resolved"] / summary["total"]) * 100, 1)

        top_processes = sorted(proc_map.values(), key=lambda x: (-x["total"], -x["criticalHigh"]))[:8]
        unresolved.sort(key=lambda x: (-sev_weight.get(x.get("severity", ""), 0), x.get("report_date", "")), reverse=False)
        # Sort unresolved: highest severity first, newest date/id first
        unresolved.sort(key=lambda x: (sev_weight.get(x.get("severity", ""), 0), x.get("report_date", ""), x.get("id", 0)), reverse=True)

        self._send_json(
            200,
            {
                "days": days,
                "startDate": start_str,
                "endDate": end_str,
                "line": line_val,
                "summary": summary,
                "dailyTrend": list(daily_map.values()),
                "topProcesses": top_processes,
                "unresolved": unresolved[:20],
            },
        )

    def _handle_create_report(self) -> None:
        try:
            body = self._read_json()
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return

        required = ["report_date", "shift", "line_name", "process_id", "process_name", "severity", "description", "action_taken", "reporter"]
        missing = [k for k in required if not str(body.get(k, "")).strip()]
        if missing:
            self._send_json(400, {"error": f"กรุณากรอกข้อมูลให้ครบ: {', '.join(missing)}"})
            return

        saved_photos = []
        for img_data in body.get("photos") or []:
            if isinstance(img_data, str) and img_data.startswith("data:image/"):
                try:
                    saved_photos.append(save_base64_photo(img_data, body["report_date"]))
                except Exception as exc:
                    self._send_json(400, {"error": f"บันทึกรูปภาพไม่สำเร็จ: {exc}"})
                    return

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = get_conn()
        try:
            cur = conn.execute(
                """
                INSERT INTO reports (
                    report_date, shift, line_name, process_id, process_name,
                    severity, title, description, action_taken, status,
                    reporter, handover_note, updated_by, photos_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(body["report_date"]).strip(),
                    str(body["shift"]).strip(),
                    str(body["line_name"]).strip(),
                    str(body["process_id"]).strip(),
                    str(body["process_name"]).strip(),
                    str(body["severity"]).strip(),
                    str(body.get("title", "")).strip(),
                    str(body["description"]).strip(),
                    str(body["action_taken"]).strip(),
                    str(body.get("status", "pending")).strip() or "pending",
                    str(body["reporter"]).strip(),
                    str(body.get("handover_note", "")).strip(),
                    "",
                    json.dumps(saved_photos, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (cur.lastrowid,)).fetchone()
            self._send_json(201, {"item": row_to_dict(row)})
        finally:
            conn.close()

    def _handle_update_report(self, report_id: int) -> None:
        try:
            body = self._read_json()
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return

        conn = get_conn()
        try:
            existing = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
            if not existing:
                self._send_json(404, {"error": "ไม่พบรายงานนี้"})
                return

            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            status = str(body.get("status", existing["status"])).strip()
            severity = str(body.get("severity", existing["severity"])).strip()
            action_taken = str(body.get("action_taken", existing["action_taken"])).strip()
            handover_note = str(body.get("handover_note", existing["handover_note"])).strip()
            updated_by = str(body.get("updated_by", existing["updated_by"])).strip()

            conn.execute(
                """
                UPDATE reports
                SET status = ?, severity = ?, action_taken = ?, handover_note = ?, updated_by = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, severity, action_taken, handover_note, updated_by, now, report_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
            self._send_json(200, {"item": row_to_dict(row)})
        finally:
            conn.close()

    def _handle_delete_report(self, report_id: int) -> None:
        conn = get_conn()
        try:
            cur = conn.execute("DELETE FROM reports WHERE id = ?", (report_id,))
            conn.commit()
            if cur.rowcount == 0:
                self._send_json(404, {"error": "ไม่พบรายงานนี้"})
                return
            self._send_json(200, {"deleted": True, "id": report_id})
        finally:
            conn.close()

    def _handle_export_csv(self, qs: dict) -> None:
        items = self._query_reports(qs)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "ID", "วันที่", "กะ", "ไลน์", "Process", "ระดับปัญหา",
            "รายละเอียดปัญหา (เกิดอะไรขึ้น)", "วิธีแก้ไข / ดำเนินการ",
            "สถานะ", "ผู้รายงาน", "หมายเหตุรับกะ/ติดตามต่อ", "ผู้อัปเดต",
            "จำนวนรูปภาพ", "เวลาที่บันทึก", "เวลาอัปเดตล่าสุด"
        ])
        shift_map = {"MORNING": "กะเช้า (07:00-19:00)", "NIGHT": "กะดึก (19:00-07:00)"}
        sev_map = {
            "critical": "วิกฤต (Critical)",
            "high": "สูง (High)",
            "medium": "ปานกลาง (Medium)",
            "low": "ต่ำ (Low)",
            "handover": "บอกต่อกะ (Handover)",
        }
        stat_map = {
            "done": "เรียบร้อยแล้ว",
            "resolved": "แก้ไขจบในกะแล้ว",
            "monitoring": "แก้ไขชั่วคราว/ติดตามต่อ",
            "pending": "ยังไม่จบ/ส่งต่อกะหน้า",
        }

        for it in items:
            writer.writerow([
                it["id"],
                it["report_date"],
                shift_map.get(it["shift"], it["shift"]),
                it["line_name"],
                it["process_name"],
                sev_map.get(it["severity"], it["severity"]),
                it["description"],
                it["action_taken"],
                stat_map.get(it["status"], it["status"]),
                it["reporter"],
                it["handover_note"],
                it["updated_by"],
                len(it.get("photos", [])),
                it["created_at"],
                it["updated_at"],
            ])

        csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
        date_tag = (qs.get("date") or [datetime.now().strftime("%Y-%m-%d")])[0]
        filename = f"shift_handover_{date_tag}.csv"
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(csv_bytes)))
        self.end_headers()
        self.wfile.write(csv_bytes)


def main() -> None:
    parser = argparse.ArgumentParser(description="Shift Handover Issue Reporting Server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8090, help="Bind port (default: 8090)")
    args = parser.parse_args()

    init_db()
    lan_ip = get_lan_ip()
    server = ThreadingHTTPServer((args.host, args.port), HandoverHandler)
    print(f"====================================================")
    print(f"  ระบบรายงานปัญหาต่อกะ (Shift Handover System)")
    print(f"  Local URL : http://localhost:{args.port}")
    print(f"  LAN URL   : http://{lan_ip}:{args.port} (สำหรับมือถือ/เครื่องอื่น)")
    print(f"  Database  : {DB_PATH}")
    print(f"  Uploads   : {UPLOAD_DIR}")
    print(f"====================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.server_close()


if __name__ == "__main__":
    main()
