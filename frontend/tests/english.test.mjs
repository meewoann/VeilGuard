// Every Vietnamese message the interface can show has an English one; none is left half translated.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8");
const VI = /[ăâđêôơưàáảãạèéẻẽẹìíỉĩịòóỏõọùúủũụỳýỷỹỵấầẩẫậắằẳẵặếềểễệốồổỗộớờởỡợứừửữự]/i;
const none = { addEventListener() {}, matches: false };
const doc = { documentElement: { dataset: {}, style: {} }, querySelectorAll: () => [], querySelector: () => null, addEventListener() {}, dispatchEvent() {} };
const ctx = vm.createContext({ document: doc, matchMedia: () => none, addEventListener() {}, localStorage: { getItem: () => null, setItem() {} }, MutationObserver: class {}, CustomEvent: class {}, Node: {}, console });
vm.runInContext(`${read("en.js")}\n${read("prefs.js")}\nglobalThis.VG = VG;`, ctx);
const english = ctx.VG.english;

/** String and template literals holding Vietnamese; ${…} becomes a sample value. */
function literals(src) {
  src = src.replace(/^\s*\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "").replace(/\s\/\/ .*$/gm, "");
  return [...src.matchAll(/"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`/g)].map((m) => (m[1] ?? m[2]).replace(/\$\{[^}]*(?:\{[^}]*\}[^}]*)*\}/g, "X7").replaceAll("\\\"", "\"").replaceAll("\\n", " ").trim()).filter((s) => VI.test(s));
}
const MESSAGES = { "local/gateway.js": /Hãy tóm tắt|<tài liệu>|^\(khoảng|^_\(câu/, "local/pdf.js": null, "local/docs.js": null, "local/ocr.js": null, "local/export.js": /^%PDF/, "../proxy/guard.js": null, "../proxy/chat.js": null };
for (const [file, skip] of Object.entries(MESSAGES)) {
  test(`${file}: every message is translated`, () => {
    const left = literals(read(file)).filter((s) => !skip?.test(s)).map((s) => [s, english(s)]).filter(([, e]) => VI.test(e));
    assert.deepEqual(left, []);
  });
}

test("app.js: what prefs_check.py does not reach (GPU, downloads, failures)", () => {
  for (const vi of ["Đã phân tích ngữ cảnh: +3 mục mới (7.4s)", "Đã phân tích ngữ cảnh (tự quét lại khi LLM sẵn sàng): +1 mục mới (2.0s)", "NER vừa sẵn sàng: đã quét lại, +2 mục mới", "LLM vừa sẵn sàng: đang quét lại…",
    "Quét sâu chờ Qwen3-0.6B: đang tải từ mạng 7% · 24/340 MB · 11.0 MB/s · còn ~30 giây. Kết quả quét nhanh đã dùng được.", "AI đang phân tích ngữ cảnh…", "Phân tích sâu không hoàn tất, đang dùng kết quả quét nhanh", "Lỗi phân tích sâu: worker crashed", "Lỗi khi quét lại: x",
    "đã tải xong, đang khởi tạo trên GPU…", "đã đọc xong, đang khởi tạo trên CPU…", "CHƯA lưu được vào máy: lần sau phải tải lại", "có sẵn trên máy (340 MB), sẽ đọc từ máy", "chưa tải (340 MB từ mạng, tự tải khi mở file đầu tiên, chỉ tải một lần)", "chưa tải (340 MB): trình duyệt chưa bật WebGPU",
    "không chạy được: không rõ lý do", "deep: đang tải AI…", "fast: đang tải NER…", "Đang tải AI 42%", "Không kiểm tra được file (Failed to fetch), nên không gửi.", "Phát hiện 2 giá trị thật trong dữ liệu gửi đi!", "Đang đọc chữ trong ảnh (OCR) trang 3/10 · 25%", "Không tạo được file (x).", "Không tải được file mẫu (404).",
    "3 trang · 18 thông tin nhạy cảm sẽ được che · quét sâu (Rule + NER + LLM + Lan truyền) trong 7400 ms", "· quét sâu đang chạy", "18 đã ẩn · ", " Quét sâu (đã quét lại) · ", " đang quét sâu lại…", "Customer · phát hiện bởi: NER, Lan truyền · độ tin cậy 0.97 · bấm để bỏ che",
    "Bật xong, mở lại trang này: Qwen3-0.6B (340 MB) tự tải, có thanh tiến trình, chỉ tải một lần.", "Xóa cuộc trò chuyện “x”? Tin nhắn và tài liệu trong đó sẽ mất, không lấy lại được.", "Chế độ mô phỏng: đang tắt lớp NER, Lan truyền. Phần tô đỏ \"LỌT\" sẽ bị gửi nguyên văn nếu thiếu lớp này.", "Đã chặn hop_dong.pdf để kiểm tra"]) {
    assert.ok(!VI.test(english(vi)), `${vi} -> ${english(vi)}`);
  }
});

test("the dictionary itself: English on the right, placeholders match", () => {
  for (const [vi, en] of ctx.VG_EN) {
    assert.ok(!VI.test(en), en);
    assert.deepEqual([...new Set(en.match(/\{\d\}/g) ?? [])].sort(), [...new Set(vi.match(/\{\d\}/g) ?? [])].sort(), vi);
  }
});

test("texts made of several parts, and texts that are not ours", () => {
  assert.equal(english("đang tải từ mạng 7% · 0.28/3.69 GB · 11.0 MB/s · còn ~6 phút"), "downloading 7% · 0.28/3.69 GB · 11.0 MB/s · ~6 min left");
  assert.equal(english(" 2 trang · 18 thông tin nhạy cảm sẽ được che · quét nhanh (Rule + NER + Lan truyền) trong 154 ms "), " 2 pages · 18 sensitive items will be masked · quick scan (Rule + NER + Propagated) in 154 ms ");
  assert.equal(english("Lớp LLM không khả dụng (trình duyệt chưa bật WebGPU), chỉ có kết quả fast"), "LLM layer not available (WebGPU is not enabled in this browser), quick result only");
  assert.equal(english("Đã hết lượt chat trong giờ này, hãy thử lại sau (khoảng 10 phút nữa)"), "No messages left this hour, please try again later (in about 10 minutes)");
  assert.equal(english("Nguyễn Văn Anh"), "Nguyễn Văn Anh");
  assert.equal(english("hợp đồng của Lan.pdf"), "hợp đồng của Lan.pdf");
});
