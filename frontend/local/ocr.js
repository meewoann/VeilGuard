// Page image -> text with Tesseract (WASM), on this device. Port of backend/app/ocr.py: same model file, same preparation, same
// corrections. Pure functions (no DOM): runs in ocr-worker.js and in Node tests. Pictures here are {w, h, px}, px = 8-bit grey.
export const MAX_EDGE = 2340;   // A4 at 200 dpi: pages are drawn this large, larger pictures are scaled down
export const MAX_PIXELS = 60_000_000;
export const MIN_CONF = 65;     // mean word confidence below this: the page is left out
export const WARN_CONF = 80;
const PSM = "6";                // one block of text: keeps every line

/** Canvas RGBA (already on white) -> grey, as PIL's convert("L"). */
export function grey(rgba, w, h) {
  const px = new Uint8Array(w * h);
  for (let i = 0, j = 0; i < px.length; i++, j += 4) px[i] = (rgba[j] * 19595 + rgba[j + 1] * 38470 + rgba[j + 2] * 7471 + 0x8000) >> 16;
  return { w, h, px };
}

/** Box-filtered downscale. */
export function shrink({ w, h, px }, W, H) {
  const out = new Uint8Array(W * H), sum = new Float64Array(w + 1);
  for (let y = 0; y < H; y++) {
    const y0 = Math.floor(y * h / H), y1 = Math.max(y0 + 1, Math.floor((y + 1) * h / H));
    const col = new Float64Array(w);
    for (let yy = y0; yy < y1; yy++) for (let x = 0, p = yy * w; x < w; x++) col[x] += px[p + x];
    for (let x = 0; x < w; x++) sum[x + 1] = sum[x] + col[x];
    for (let x = 0; x < W; x++) {
      const x0 = Math.floor(x * w / W), x1 = Math.max(x0 + 1, Math.floor((x + 1) * w / W));
      out[y * W + x] = Math.round((sum[x1] - sum[x0]) / ((x1 - x0) * (y1 - y0)));
    }
  }
  return { w: W, h: H, px: out };
}

const clampAt = (v, n) => v < 0 ? 0 : v >= n ? n - 1 : v;
/** op over a (2r+1) window, in x then in y. */
function windowed({ w, h, px }, r, op) {
  let src = px;
  for (const [dx, dy] of [[1, 0], [0, 1]]) {
    const out = new Float32Array(w * h), n = 2 * r + 1, win = new Float32Array(n);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      for (let k = -r; k <= r; k++) win[k + r] = src[clampAt(y + k * dy, h) * w + clampAt(x + k * dx, w)];
      out[y * w + x] = op(win);
    }
    src = out;
  }
  return { w, h, px: src };
}
const max = (a) => { let m = 0; for (const v of a) if (v > m) m = v; return m; };
const mean = (a) => { let s = 0; for (const v of a) s += v; return s / a.length; };

/** Even lighting: every pixel relative to the paper around it. */
function flatten(img) {
  const { w, h, px } = img, W = Math.ceil(w / 8), H = Math.ceil(h / 8);
  const bg = windowed(windowed(shrink(img, W, H), 4, max), 4, mean).px, out = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) {
    const fy = clampAt((y + .5) * H / h - .5, H), y0 = Math.floor(fy), y1 = Math.min(H - 1, y0 + 1), ty = fy - y0;
    for (let x = 0; x < w; x++) {
      const fx = Math.min(W - 1, Math.max(0, (x + .5) * W / w - .5)), x0 = Math.floor(fx), x1 = Math.min(W - 1, x0 + 1), tx = fx - x0;
      const b = (bg[y0 * W + x0] * (1 - tx) + bg[y0 * W + x1] * tx) * (1 - ty) + (bg[y1 * W + x0] * (1 - tx) + bg[y1 * W + x1] * tx) * ty;
      out[y * w + x] = Math.min(255, px[y * w + x] / Math.max(b, 1) * 255);
    }
  }
  return { w, h, px: out };
}

/** Angle (degrees) that makes the lines horizontal: the one whose row profile is the sharpest. */
export function skew(img) {
  const k = Math.min(1, 700 / Math.max(img.w, img.h)), { w, h, px } = shrink(img, Math.round(img.w * k), Math.round(img.h * k));
  const xs = [], ys = [];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (px[y * w + x] < 170) { xs.push(x); ys.push(y); }
  if (ys.length < 50) return 0;
  let best = [-1, 0, 0];
  for (let deg = -10; deg <= 10; deg += .5) {
    const t = Math.tan(deg * Math.PI / 180), rows = new Float64Array(h + 2 * w + 2);
    for (let i = 0; i < ys.length; i++) rows[Math.max(0, Math.floor(ys[i] - xs[i] * t + w))]++;
    const sharp = rows.reduce((s, v) => s + v * v, 0), c = [sharp, -Math.abs(deg), deg];
    if (c[0] > best[0] || (c[0] === best[0] && (c[1] > best[1] || (c[1] === best[1] && c[2] > best[2])))) best = c;
  }
  return best[2];
}

/** Counter-clockwise, on a larger white page. */
function rotate({ w, h, px }, deg) {
  const a = deg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
  const W = Math.ceil(Math.abs(w * c) + Math.abs(h * s)), H = Math.ceil(Math.abs(w * s) + Math.abs(h * c)), out = new Uint8Array(W * H).fill(255);
  const at = (x, y) => x < 0 || y < 0 || x >= w || y >= h ? 255 : px[y * w + x];
  for (let Y = 0; Y < H; Y++) for (let X = 0; X < W; X++) {
    const dx = X + .5 - W / 2, dy = Y + .5 - H / 2, x = dx * c - dy * s + w / 2 - .5, y = dx * s + dy * c + h / 2 - .5;
    const x0 = Math.floor(x), y0 = Math.floor(y);
    if (x0 < -1 || y0 < -1 || x0 >= w || y0 >= h) continue;
    const tx = x - x0, ty = y - y0;
    out[Y * W + X] = (at(x0, y0) * (1 - tx) + at(x0 + 1, y0) * tx) * (1 - ty) + (at(x0, y0 + 1) * (1 - tx) + at(x0 + 1, y0 + 1) * tx) * ty + .5;
  }
  return { w: W, h: H, px: out };
}

/** Quarter turns, exact. */
function turn(img, deg) {
  const { w, h, px } = img;
  if (!deg) return img;
  const [W, H] = deg === 180 ? [w, h] : [h, w], out = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const [X, Y] = deg === 90 ? [y, w - 1 - x] : deg === 180 ? [w - 1 - x, h - 1 - y] : [h - 1 - y, x];
    out[Y * W + X] = px[y * w + x];
  }
  return { w: W, h: H, px: out };
}

export function prepare(img) {
  const k = MAX_EDGE / Math.max(img.w, img.h);
  if (k < 1) img = shrink(img, Math.round(img.w * k), Math.round(img.h * k));
  return flatten(img);
}

function straight(img) {
  const deg = skew(img);
  return Math.abs(deg) >= 2 ? rotate(img, deg) : img;  // Tesseract copes with less
}

const DIGIT = { O: "0", o: "0", I: "1", l: "1", "§": "8" };
const count = (s, rx) => (s.match(rx) || []).length;
/** Undo the misreadings that hide a number or an email from the detectors. */
export function fix(text) {
  return text
    .replace(/(?<![\p{L}\p{N}_])[0-9OoIl§]+(?:[.,/:+-][0-9OoIl§]+)*(?![\p{L}\p{N}_])/gu, (t) => {
      const digits = count(t, /\d/g);
      return digits >= 3 && digits >= 2 * count(t, /[OoIl§]/g) ? t.replace(/[OoIl§]/g, (c) => DIGIT[c]) : t;
    })
    .replace(/(?<![0-9])0(?: ?[0-9]){2} ?[0-3](?: ?[0-9]){8}(?! ?[0-9])/g, (t) => t.replaceAll(" ", ""))  // CCCD in pieces
    .replace(/\(@/g, "@");
}

/** Tesseract ready to read: core = TesseractCore module factory's result, model = bytes of vie.traineddata. */
export function openTesseract(core, model) {
  core.FS.writeFile("vie.traineddata", model);
  const api = new core.TessBaseAPI();
  if (api.Init(".", "vie", 1)) throw new Error("Tesseract init failed");
  api.SetVariable("tessedit_pageseg_mode", PSM);
  return { core, api };
}

function recognize({ core, api }, img) {
  const head = new TextEncoder().encode(`P5\n${img.w} ${img.h}\n255\n`), pgm = new Uint8Array(head.length + img.px.length);
  pgm.set(head);
  pgm.set(img.px, head.length);
  core.FS.writeFile("/input", pgm);
  api.SetImageFile(1, 0);
  api.Recognize(null);
  const text = api.GetUTF8Text(), conf = text.trim() ? api.MeanTextConf() : 0;
  api.Clear();
  return { text, conf };
}

/** {text, conf 0-100}. Turned pages are tried the other ways round. */
export function read(tess, img) {
  img = prepare(img);
  let best = { text: "", conf: 0 };
  for (const deg of [0, 90, 270, 180]) {
    const r = recognize(tess, straight(turn(img, deg)));
    if (r.conf > best.conf) best = r;
    if (r.conf >= 75) break;
  }
  return { text: fix(best.text), conf: best.conf };
}

const list = (pages) => pages.slice(0, 20).join(", ") + (pages.length > 20 ? "…" : "");
/** What the user must know about pages read by OCR (page numbers from 1). */
export function notes(read, weak, lost) {
  return [
    read.length && `Chữ ở trang ${list(read)} đọc từ ảnh (OCR), có thể sai vài ký tự: hãy so với bản gốc trước khi gửi`,
    weak.length && `Ảnh trang ${list(weak)} mờ, dễ đọc sai: kiểm tra kỹ tên và số`,
    lost.length && `Trang ${list(lost)} không đọc được nên không có trong bản gửi đi`,
  ].filter(Boolean);
}
