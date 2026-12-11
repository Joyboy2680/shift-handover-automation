/**
 * Minimal spec-compliant QR Code generator (Byte mode, ECC Level M, Versions 1..6)
 * Zero external dependencies — works 100% offline.
 */
(function (global) {
  "use strict";

  // GF(256) with primitive polynomial 0x11D
  const EXP = new Uint8Array(512);
  const LOG = new Uint8Array(256);
  (function initGF() {
    let x = 1;
    for (let i = 0; i < 255; i++) {
      EXP[i] = x;
      LOG[x] = i;
      x <<= 1;
      if (x & 0x100) x ^= 0x11d;
    }
    for (let i = 255; i < 512; i++) {
      EXP[i] = EXP[i - 255];
    }
  })();

  function gfMul(a, b) {
    if (a === 0 || b === 0) return 0;
    return EXP[LOG[a] + LOG[b]];
  }

  function rsGenerator(degree) {
    let poly = [1];
    for (let i = 0; i < degree; i++) {
      const next = new Array(poly.length + 1).fill(0);
      const factor = EXP[i];
      for (let j = 0; j < poly.length; j++) {
        next[j] ^= poly[j];
        next[j + 1] ^= gfMul(poly[j], factor);
      }
      poly = next;
    }
    return poly;
  }

  function rsRemainder(data, ecCount) {
    const gen = rsGenerator(ecCount);
    const res = new Uint8Array(data.length + ecCount);
    res.set(data, 0);
    for (let i = 0; i < data.length; i++) {
      const coef = res[i];
      if (coef !== 0) {
        for (let j = 0; j < gen.length; j++) {
          res[i + j] ^= gfMul(gen[j], coef);
        }
      }
    }
    return res.slice(data.length);
  }

  // Version 1..6 ECC Level M specs: [totalDataBytes, ecBytesPerBlock, numBlocks, alignPositions]
  const VERSIONS = {
    1: { totalData: 16, ecPerBlock: 10, blocks: 1, align: [] },
    2: { totalData: 28, ecPerBlock: 16, blocks: 1, align: [6, 18] },
    3: { totalData: 44, ecPerBlock: 26, blocks: 1, align: [6, 22] },
    4: { totalData: 64, ecPerBlock: 18, blocks: 2, align: [6, 26] },
    5: { totalData: 86, ecPerBlock: 24, blocks: 2, align: [6, 30] },
    6: { totalData: 108, ecPerBlock: 16, blocks: 4, align: [6, 34] }
  };

  function chooseVersion(byteLen) {
    for (let v = 1; v <= 6; v++) {
      // 4 bits mode + 8 bits len + 8*byteLen + 4 bits terminator -> ceil(/8)
      const neededBytes = Math.ceil((4 + 8 + byteLen * 8) / 8);
      if (neededBytes <= VERSIONS[v].totalData) return v;
    }
    throw new Error("URL too long for QR Version 1-6");
  }

  function encodeData(bytes, version) {
    const spec = VERSIONS[version];
    const bits = [];
    function pushBits(val, len) {
      for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1);
    }

    pushBits(0b0100, 4); // Byte mode
    pushBits(bytes.length, 8);
    for (let i = 0; i < bytes.length; i++) pushBits(bytes[i], 8);

    const maxBits = spec.totalData * 8;
    const term = Math.min(4, maxBits - bits.length);
    for (let i = 0; i < term; i++) bits.push(0);
    while (bits.length % 8 !== 0) bits.push(0);

    const dataBytes = [];
    for (let i = 0; i < bits.length; i += 8) {
      let b = 0;
      for (let j = 0; j < 8; j++) b = (b << 1) | bits[i + j];
      dataBytes.push(b);
    }
    const padBytes = [0xec, 0x11];
    let p = 0;
    while (dataBytes.length < spec.totalData) {
      dataBytes.push(padBytes[p % 2]);
      p++;
    }

    // Split into blocks & compute RS
    const blockSize = Math.floor(spec.totalData / spec.blocks);
    const extra = spec.totalData % spec.blocks;
    const dataBlocks = [];
    const ecBlocks = [];
    let offset = 0;
    for (let b = 0; b < spec.blocks; b++) {
      const len = blockSize + (b >= spec.blocks - extra ? 1 : 0);
      const blk = Uint8Array.from(dataBytes.slice(offset, offset + len));
      offset += len;
      dataBlocks.push(blk);
      ecBlocks.push(rsRemainder(blk, spec.ecPerBlock));
    }

    // Interleave data codewords + EC codewords
    const finalBytes = [];
    const maxDataLen = blockSize + (extra > 0 ? 1 : 0);
    for (let i = 0; i < maxDataLen; i++) {
      for (let b = 0; b < spec.blocks; b++) {
        if (i < dataBlocks[b].length) finalBytes.push(dataBlocks[b][i]);
      }
    }
    for (let i = 0; i < spec.ecPerBlock; i++) {
      for (let b = 0; b < spec.blocks; b++) {
        finalBytes.push(ecBlocks[b][i]);
      }
    }
    return finalBytes;
  }

  function formatInfoBits(mask) {
    // ECC Level M = 00
    const data = (0b00 << 3) | mask;
    let rem = data << 10;
    const gen = 0b10100110111;
    for (let i = 14; i >= 10; i--) {
      if ((rem >> i) & 1) rem ^= gen << (i - 10);
    }
    return ((data << 10) | rem) ^ 0b101010000010010;
  }

  function buildMatrix(text) {
    const encoder = new TextEncoder();
    const bytes = encoder.encode(text);
    const version = chooseVersion(bytes.length);
    const spec = VERSIONS[version];
    const codewords = encodeData(bytes, version);
    const size = 17 + version * 4;

    const modules = Array.from({ length: size }, () => new Int8Array(size)); // 0=unset, 1=white, 2=black
    const isFunc = Array.from({ length: size }, () => new Uint8Array(size));

    function setFunc(r, c, black) {
      if (r < 0 || r >= size || c < 0 || c >= size) return;
      modules[r][c] = black ? 2 : 1;
      isFunc[r][c] = 1;
    }

    function drawFinder(r0, c0) {
      for (let dr = -1; dr <= 7; dr++) {
        for (let dc = -1; dc <= 7; dc++) {
          const r = r0 + dr;
          const c = c0 + dc;
          if (r < 0 || r >= size || c < 0 || c >= size) continue;
          const inOuter = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
          const onBorder = dr === 0 || dr === 6 || dc === 0 || dc === 6;
          const inCenter = dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4;
          setFunc(r, c, inOuter && (onBorder || inCenter));
        }
      }
    }

    drawFinder(0, 0);
    drawFinder(0, size - 7);
    drawFinder(size - 7, 0);

    // Alignment patterns
    const pos = spec.align;
    for (let i = 0; i < pos.length; i++) {
      for (let j = 0; j < pos.length; j++) {
        const rCenter = pos[i];
        const cCenter = pos[j];
        if (isFunc[rCenter][cCenter]) continue;
        for (let dr = -2; dr <= 2; dr++) {
          for (let dc = -2; dc <= 2; dc++) {
            const black = Math.abs(dr) === 2 || Math.abs(dc) === 2 || (dr === 0 && dc === 0);
            setFunc(rCenter + dr, cCenter + dc, black);
          }
        }
      }
    }

    // Timing patterns
    for (let i = 8; i < size - 8; i++) {
      setFunc(6, i, i % 2 === 0);
      setFunc(i, 6, i % 2 === 0);
    }

    // Dark module
    setFunc(size - 8, 8, true);

    // Reserve format info cells
    for (let i = 0; i < 9; i++) {
      if (i !== 6) {
        isFunc[8][i] = 1;
        isFunc[i][8] = 1;
      }
    }
    for (let i = 0; i < 8; i++) {
      isFunc[8][size - 1 - i] = 1;
      isFunc[size - 1 - i][8] = 1;
    }

    // Place data bits (zig-zag upward/downward)
    const bitStream = [];
    for (const b of codewords) {
      for (let k = 7; k >= 0; k--) bitStream.push((b >> k) & 1);
    }

    let bitIdx = 0;
    let upward = true;
    for (let right = size - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (let step = 0; step < size; step++) {
        const r = upward ? size - 1 - step : step;
        for (let dx = 0; dx < 2; dx++) {
          const c = right - dx;
          if (!isFunc[r][c]) {
            const bit = bitIdx < bitStream.length ? bitStream[bitIdx++] : 0;
            modules[r][c] = bit ? 2 : 1;
          }
        }
      }
      upward = !upward;
    }

    // Pick best mask (0..7)
    const maskFns = [
      (r, c) => (r + c) % 2 === 0,
      (r, c) => r % 2 === 0,
      (r, c) => c % 3 === 0,
      (r, c) => (r + c) % 3 === 0,
      (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0,
      (r, c) => ((r * c) % 2) + ((r * c) % 3) === 0,
      (r, c) => (((r * c) % 2) + ((r * c) % 3)) % 2 === 0,
      (r, c) => (((r + c) % 2) + ((r * c) % 3)) % 2 === 0
    ];

    function applyMaskAndFormat(maskIdx) {
      const grid = modules.map((row) => Int8Array.from(row));
      const fn = maskFns[maskIdx];
      for (let r = 0; r < size; r++) {
        for (let c = 0; c < size; c++) {
          if (!isFunc[r][c] && fn(r, c)) {
            grid[r][c] = grid[r][c] === 2 ? 1 : 2;
          }
        }
      }
      const fmt = formatInfoBits(maskIdx);
      for (let i = 0; i < 6; i++) {
        const bit = ((fmt >> (14 - i)) & 1) ? 2 : 1;
        grid[8][i] = bit;
        grid[size - 1 - i][8] = bit;
      }
      grid[8][7] = ((fmt >> (14 - 6)) & 1) ? 2 : 1;
      grid[size - 7][8] = ((fmt >> (14 - 6)) & 1) ? 2 : 1;
      grid[8][8] = ((fmt >> (14 - 7)) & 1) ? 2 : 1;
      grid[8][size - 8] = ((fmt >> (14 - 7)) & 1) ? 2 : 1;
      grid[7][8] = ((fmt >> (14 - 8)) & 1) ? 2 : 1;
      grid[8][size - 7] = ((fmt >> (14 - 8)) & 1) ? 2 : 1;
      for (let i = 9; i < 15; i++) {
        const bit = ((fmt >> (14 - i)) & 1) ? 2 : 1;
        grid[14 - i][8] = bit;
        grid[8][size - 15 + i] = bit;
      }
      return grid;
    }

    function penalty(grid) {
      let score = 0;
      for (let r = 0; r < size; r++) {
        let run = 1;
        for (let c = 1; c < size; c++) {
          if (grid[r][c] === grid[r][c - 1]) {
            run++;
            if (run === 5) score += 3;
            else if (run > 5) score += 1;
          } else run = 1;
        }
      }
      for (let c = 0; c < size; c++) {
        let run = 1;
        for (let r = 1; r < size; r++) {
          if (grid[r][c] === grid[r - 1][c]) {
            run++;
            if (run === 5) score += 3;
            else if (run > 5) score += 1;
          } else run = 1;
        }
      }
      for (let r = 0; r < size - 1; r++) {
        for (let c = 0; c < size - 1; c++) {
          const v = grid[r][c];
          if (v === grid[r][c + 1] && v === grid[r + 1][c] && v === grid[r + 1][c + 1]) score += 3;
        }
      }
      return score;
    }

    let bestGrid = null;
    let bestScore = Infinity;
    for (let m = 0; m < 8; m++) {
      const g = applyMaskAndFormat(m);
      const s = penalty(g);
      if (s < bestScore) {
        bestScore = s;
        bestGrid = g;
      }
    }
    return bestGrid;
  }

  function renderQRToCanvas(canvas, text, pxSize = 220) {
    const grid = buildMatrix(text);
    const count = grid.length;
    const quiet = 4;
    const total = count + quiet * 2;
    const scale = Math.max(4, Math.floor(pxSize / total));
    const dim = total * scale;

    canvas.width = dim;
    canvas.height = dim;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, dim, dim);
    ctx.fillStyle = "#0f172a";
    for (let r = 0; r < count; r++) {
      for (let c = 0; c < count; c++) {
        if (grid[r][c] === 2) {
          ctx.fillRect((c + quiet) * scale, (r + quiet) * scale, scale, scale);
        }
      }
    }
  }

  global.renderQRToCanvas = renderQRToCanvas;
})(window);
