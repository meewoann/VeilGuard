// pdf.js extraction must give the same text as PyMuPDF on the fixtures, and block the same files.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import * as pdfjs from "pdfjs-dist/legacy/build/pdf.mjs";

import { extractText, PdfError } from "../local/pdf.js";

const { pdfs } = JSON.parse(readFileSync(new URL("./parity.json", import.meta.url), "utf8"));
const FX = new URL("../../backend/fixtures/", import.meta.url);
// Known difference: pdf.js collapses runs of spaces that PyMuPDF keeps ("1988          Giới tính"). Offsets in the
// browser all come from pdf.js's own text, so only the words have to match.
const squeeze = (pages) => pages.map((p) => p.replace(/ {2,}/g, " "));

for (const p of pdfs.filter((p) => !p.file.startsWith("scan_"))) {  // scans need a canvas: ui_smoke.py
  test(`pdf ${p.file}`, async () => {
    const data = new Uint8Array(readFileSync(new URL(p.file, FX)));
    if (p.error) await assert.rejects(extractText(pdfjs, data), (e) => e instanceof PdfError && e.message === p.error);
    else assert.deepEqual(squeeze(await extractText(pdfjs, data)), squeeze(p.pages));
  });
}

test("not a pdf", async () => {
  await assert.rejects(extractText(pdfjs, new TextEncoder().encode("hello")), { message: "Không phải file PDF" });
  await assert.rejects(extractText(pdfjs, new TextEncoder().encode("%PDF-1.4 garbage")), PdfError);
});
