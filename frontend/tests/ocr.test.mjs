// OCR: the browser reads a picture as the Python server does (same Tesseract model, same preparation).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";

import { extract } from "../local/docs.js";
import { fix, notes, openTesseract, read, skew } from "../local/ocr.js";
import { PdfError, useOcr } from "../local/pdf.js";

const { ocr } = JSON.parse(readFileSync(new URL("./parity.json", import.meta.url), "utf8"));
const factory = createRequire(import.meta.url)("tesseract.js-core/tesseract-core-simd-lstm.js");
const tess = openTesseract(await factory({ printErr: () => {} }), new Uint8Array(readFileSync(new URL("../assets/ocr/vie.traineddata", import.meta.url))));

for (const c of ocr.images) {
  test(`ocr ${c.name}`, () => {
    const img = { w: c.w, h: c.h, px: new Uint8Array(Buffer.from(c.px, "base64")) };
    if (c.name !== "turned") assert.ok(Math.abs(skew(img) - c.skew) <= .5, `skew ${skew(img)} ${c.skew}`);
    const r = read(tess, img);
    // resampling and Tesseract builds differ a little: one word may be read differently, not more
    const [a, b] = [r.text, c.text].map((t) => t.split(/\s+/).filter(Boolean));
    assert.equal(a.length, b.length);
    assert.ok(a.filter((w, i) => w !== b[i]).length <= 1, `${r.text}\n---\n${c.text}`);
    assert.ok(Math.abs(r.conf - c.conf) <= 5, `${r.conf} ${c.conf}`);
  });
}

test("corrections and notes", () => {
  for (const [raw, want] of ocr.fix) assert.equal(fix(raw), want);
  assert.deepEqual(notes([1, 2], [2], Array.from({ length: 29 }, (_, i) => i + 1)), ocr.notes);
});

test("unreadable pages are left out and reported; nothing readable is blocked", () => {
  const pages = useOcr(["", "", "x".repeat(30)], [[0, { text: "chữ rõ ràng đủ dài", conf: 92, image: true }], [1, { text: "rác", conf: 40, image: true }]]);
  assert.equal(pages[0], "chữ rõ ràng đủ dài");
  assert.equal(pages[1], "");
  assert.ok(pages.notes.some((n) => n.startsWith("Trang 2 không")));
  assert.throws(() => useOcr([""], [[0, { text: "rác", conf: 40, image: true }]]), PdfError);
});

test("a picture that cannot be decoded is blocked", async () => {
  await assert.rejects(extract("a.png", new Uint8Array([0x89, 0x50, 0x4e, 0x47, 13, 10, 1, 2, 3])), PdfError);
});
