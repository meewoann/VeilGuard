// Word/Excel/PowerPoint/text: the browser reads exactly what the Python server reads, and blocks the same files.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { extract, Zip } from "../local/docs.js";
import { PdfError } from "../local/pdf.js";

const { files } = JSON.parse(readFileSync(new URL("./parity.json", import.meta.url), "utf8"));
const FX = new URL("../../backend/fixtures/", import.meta.url);
export const read = (f) => new Uint8Array(readFileSync(new URL(f, FX)));

for (const f of files) {
  test(`file ${f.file}`, async () => {
    if (f.error) await assert.rejects(extract(f.file, read(f.file)), (e) => e instanceof PdfError && e.message === f.error);
    else assert.deepEqual(await extract(f.file, read(f.file)), f.pages);
  });
}

test("unknown, legacy, truncated and lying files are blocked", async () => {
  const docx = read("don_tro_cap.docx");
  for (const [name, data] of [["a.exe", new Uint8Array(40)], ["a.doc", new Uint8Array([0xd0, 0xcf, 0x11, 0xe0, 0, 0])], ["a.txt", new Uint8Array([0xc3, 0x28])],
    ["a.txt", new Uint8Array([65, 0, 66])], ["a.docx", docx.subarray(0, docx.length / 2)], ["a.txt", new Uint8Array()], ["a.png", new TextEncoder().encode("Nguyễn Văn A")]]) {
    await assert.rejects(extract(name, data), PdfError, name);
  }
  const lie = docx.slice();  // the central directory claims every part is 10 bytes long
  const at = new Zip(lie).parts.get("word/document.xml");
  assert.ok(at.size > 10);
  for (let i = 0; i < lie.length - 4; i++) if (lie[i] === 0x50 && lie[i + 1] === 0x4b && lie[i + 2] === 1 && lie[i + 3] === 2) lie.set([10, 0, 0, 0], i + 24);
  await assert.rejects(extract("a.docx", lie), PdfError);
});
