# 📋 ระบบรายงานปัญหาต่อกะ (Shift Handover Issue Reporting System)

ระบบรายงานปัญหาประจำวันและส่งต่อกะสำหรับไลน์ **IEE VitaSense (Automation 1 & Automation 2)**  
ใช้งานได้ทั้งแบบ **แอปบนเครื่องคอมพิวเตอร์ (PC App)** และเป็น **เซิร์ฟเวอร์สำหรับแอปบนมือถือ (Mobile PWA)** เพื่อถ่ายรูปหน้างานและส่งต่อข้อมูลระหว่างกะเช้า ↔ กะดึก

---

## ✨ ฟีเจอร์หลัก
- **แผนผัง Process แบบโต้ตอบ (Interactive Process Map)** ครบทั้ง 2 ไลน์:
  - **Automation 1 (5 Process)**: `ICT + Flashing` → `FCT` → `Flip` → `Milling + Cutting` → `Unload`
  - **Automation 2 (11 Process / Cell 1–6)**: `Load Carrier` → `Dust Removal` → `Press-Fit` → `Heat Staking` → `Assy Cover` → `Print Label` → `Dispensing` → `UV Curing` → `AOI UV` → `Leakage Test` → `OK / NG Sep.`
- **รายงานแยกรายวันและรายกะ**: กะเช้า (`07:00–19:00`) → ส่งต่อกะดึก และ กะดึก (`19:00–07:00`) → ส่งต่อกะเช้า
- **ระดับความรุนแรงของปัญหา**: 🔴 วิกฤต (ไลน์หยุด) / 🟠 สูง / 🟡 ปานกลาง / 🔵 ต่ำ
- **ถ่ายรูปจากกล้องมือถือ & อัปโหลดรูป**: ย่อขนาดอัตโนมัติและจัดเก็บลงเครื่องเซิร์ฟเวอร์
- **ส่งต่อ & ปิดงานข้ามกะ**: กะถัดไปสามารถกด **อัปเดต / รับทราบต่อกะ** เพื่อบันทึกการแก้ไขเพิ่มเติมหรือปิดงานได้
- **QR Code เชื่อมต่อมือถือแบบ Offline**: เปิดหน้าต่าง `📱 มือถือ / ติดตั้งแอป` เพื่อสแกน QR เข้าใช้งานและติดตั้งเป็นแอปบนมือถือ (PWA)
- **Export Excel (CSV)** และ **พิมพ์ใบส่งต่อกะ**

---

## 🚀 การติดตั้งจาก GitHub (ใช้เวลาไม่ถึง 1 นาที)

> **สิ่งที่ต้องมี**: Windows + [Python 3.10+](https://www.python.org/downloads/) (ไม่ต้องติดตั้ง library เพิ่มเติม)

### วิธีที่ 1: Clone ด้วย Git
```bash
git clone https://github.com/Joyboy2680/shift-handover-automation.git
cd shift-handover-automation
```

### วิธีที่ 2: Download ZIP
1. กดปุ่ม **Code → Download ZIP** จากหน้า GitHub แล้วแตกไฟล์ลงในโฟลเดอร์ที่ต้องการ

---

## 💻 การใช้งานเป็นแอปในเครื่อง PC และเซิร์ฟเวอร์ให้มือถือ

1. **สร้างทางลัดแอปบนหน้า Desktop (ทำครั้งแรกครั้งเดียว)**:
   - ดับเบิลคลิก `install_desktop_shortcut.bat` → จะได้ไอคอน **`ระบบรายงานปัญหาต่อกะ`** บนหน้า Desktop
2. **เปิดแอปในเครื่อง PC (พร้อมรัน Server ให้มือถืออัตโนมัติ)**:
   - ดับเบิลคลิก `start_app.bat` (หรือไอคอนบน Desktop)
   - ระบบจะรัน Server พื้นหลังที่พอร์ต `8090` และเปิดหน้าต่างโปรแกรมแบบ Standalone App (Edge / Chrome App Mode)
3. **เปิดเป็น Server อย่างเดียว (แสดงหน้าต่าง Log)**:
   - ดับเบิลคลิก `start_server_only.bat`
4. **ปลดล็อก Firewall เพื่อให้มือถือเข้าได้ (ทำครั้งแรกครั้งเดียวบนเครื่อง Server)**:
   - ดับเบิลคลิก `allow_firewall.bat` (กด Yes เพื่อสิทธิ์ Administrator) สำหรับเปิดพอร์ต TCP `8090`

---

## 📱 การเชื่อมต่อและติดตั้งเป็นแอปบนมือถือ (PWA)

1. เชื่อมต่อมือถือให้อยู่ใน **Wi-Fi / วง LAN เดียวกัน** กับเครื่อง PC Server
2. บนหน้าจอ PC กดปุ่ม **`📱 มือถือ / ติดตั้งแอป`** ที่มุมขวาบน
3. ใช้กล้องมือถือสแกน **QR Code** (หรือพิมพ์ URL `http://<IP ของเครื่อง>:8090`)
4. **ติดตั้งเป็นไอคอนแอปบนมือถือ**:
   - **Android (Chrome)**: กดเมนู `⋮` → **เพิ่มลงในหน้าจอหลัก (Add to Home screen)**
   - **iPhone / iPad (Safari)**: กดปุ่ม **Share** → **เพิ่มไปยังหน้าจอโฮม (Add to Home Screen)**

---

## 📁 โครงสร้างไฟล์
- `server.py` — เว็บเซิร์ฟเวอร์และ REST API (Python 3 stdlib + SQLite3)
- `index.html` — หน้าแอปหลักสำหรับ PC และมือถือ
- `manifest.json`, `sw.js`, `icon-192.png`, `icon-512.png` — ไฟล์สำหรับติดตั้งเป็น PWA App
- `qr.js` — ตัวสร้าง QR Code แบบ Offline 100%
- `start_app.bat` — เปิดเซิร์ฟเวอร์ + หน้าต่างแอปบน PC
- `start_server_only.bat` — รันเฉพาะเซิร์ฟเวอร์
- `install_desktop_shortcut.bat` — สร้างไอคอนลัดบน Desktop
- `allow_firewall.bat` — เปิดพอร์ต `8090` ใน Windows Firewall
- `data/handover.db` — ฐานข้อมูลรายงาน (สร้างอัตโนมัติ, ไม่ถูกอัปขึ้น GitHub)
- `uploads/` — โฟลเดอร์เก็บรูปภาพแยกตามวันที่ (สร้างอัตโนมัติ, ไม่ถูกอัปขึ้น GitHub)
