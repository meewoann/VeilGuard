// Exports: what is written is exactly the masked text, in every format, and nothing else of the original file.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { test } from "node:test";

import * as pdfjs from "pdfjs-dist/legacy/build/pdf.mjs";

import { extract, Zip } from "../local/docs.js";
import { exportAs, formatsFor, maskPages, parseCsv } from "../local/export.js";
import { rulesDetect, Vault } from "../local/pipeline.js";

const FX = new URL("../../backend/fixtures/", import.meta.url);
const font = async () => new Uint8Array(readFileSync(new URL("../assets/fonts/BeVietnamPro-Regular.ttf", import.meta.url)));
const bytes = async (blob) => new Uint8Array(await blob.arrayBuffer());

async function open(name, extra = [], data = new Uint8Array(readFileSync(new URL(name, FX)))) {
  const file = new File([data], name);  // pdf.js takes the buffer it is given
  const pages = await extract(name, data, async () => pdfjs), text = pages.join("\n\n");
  const ents = rulesDetect(text);
  for (const v of extra) for (let i = text.indexOf(v); i >= 0; i = text.indexOf(v, i + v.length)) if (!ents.some((e) => e.start < i + v.length && i < e.end)) ents.push({ label: "Customer", text: v, start: i, end: i + v.length });
  ents.sort((a, b) => a.start - b.start);
  const vault = new Vault(), masked = vault.mask(text, ents);
  return { doc: { file, pages, spans: ents.map((e) => [e.start, e.end, vault.placeholder(e.label, e.text)]) }, masked, values: ents.map((e) => e.text) };
}
const squash = (s) => s.replace(/\s+/g, "");
async function allXml(blob) {
  const z = new Zip(await bytes(blob));
  return (await Promise.all([...z.parts.keys()].map((n) => z.text(n)))).join("\n");
}

for (const name of ["hop_dong_tin_dung.pdf", "don_tro_cap.docx", "bang_nhan_su.xlsx", "bao_cao.pptx", "khach_hang.csv", "ghi_chu.txt"]) {
  for (const { id } of formatsFor(name)) {
    test(`${name} -> ${id}`, async () => {
      const { doc, masked, values } = await open(name);
      assert.ok(values.length > 0);
      assert.equal(maskPages(doc.pages, doc.spans).join("\n\n"), masked);
      const { blob } = await exportAs(id, doc, font);
      const back = (await extract(`x.${id}`, await bytes(blob), async () => pdfjs)).join("\n");
      const plain = (s) => squash(s.replace(/[",]/g, ""));  // csv quoting
      if (["csv", "xlsx"].includes(id)) assert.equal(plain(back), plain(masked));
      else assert.equal(squash(back), squash(masked));
      if (["docx", "xlsx"].includes(id)) { const xml = await allXml(blob); for (const v of values) assert.ok(!xml.includes(v), v); }
    });
  }
}

/** The fixture without its text box and comment: the shape the formatting-preserving path handles. */
async function plainDocx() {
  const z = new Zip(new Uint8Array(readFileSync(new URL("don_tro_cap.docx", FX))));
  const src = await z.text("word/document.xml");
  return { z, src: src.replace(/<mc:AlternateContent>[\s\S]*?<\/mc:AlternateContent>/, "") };
}

test("Word keeps its formatting; metadata, deleted text, links, bookmarks and authors are gone", async () => {
  const { z, src } = await plainDocx();
  const { makeZip } = await import("../local/export.js");
  const parts = {};
  for (const n of z.parts.keys()) parts[n] = n === "word/document.xml" ? src : await z.text(n);
  const data = await bytes(await makeZip(parts, ""));
  const { doc, masked, values } = await open("don.docx", ["Đặng Thùy Linh", "viêm khớp dạng thấp"], data);
  const { blob, kept } = await exportAs("docx", doc, font), xml = await allXml(blob);
  assert.equal(kept, true);
  for (const keep of ['w:val="Heading1"', "<w:b/>", "<w:tbl>", "[Customer_1]", "headerReference", 'w:br w:type="page"']) assert.ok(xml.includes(keep), keep);
  for (const gone of [...values, "Thùy", "bi-mat", "Bí Mật", "Văn Cũ", "Dang_Thuy", "mailto", "docProps", "w:ins ", "commentReference"]) assert.ok(!xml.includes(gone), gone);
  assert.ok(squash(masked).startsWith(squash((await extract("x.docx", await bytes(blob))).join(""))));
  writeFileSync(`${tmpdir()}/veilguard-kept.docx`, await bytes(blob));
});

test("a Word file with text boxes falls back to a new document with all its text", async () => {
  const { doc } = await open("don_tro_cap.docx", ["Đặng Thành Đô"]);
  const xml = await allXml((await exportAs("docx", doc, font)).blob);
  assert.ok(xml.includes("Hộp chữ: liên hệ ông [Customer_"));
  assert.ok(!xml.includes("Heading1"));
});

test("csv cells, values across pages, control characters", async () => {
  assert.deepEqual(parseCsv('a,"b ""x"", c"\n1,\n'), [["a", 'b "x", c'], ["1", ""]]);
  assert.deepEqual(parseCsv("a;b\n1;2"), [["a", "b"], ["1", "2"]]);
  assert.deepEqual(maskPages(["abcd", "efgh"], [[2, 8, "[X_1]"]]), ["ab[X_1]", "gh"]);
  const file = new File(["x"], "a.txt");
  const back = await extract("x.docx", await bytes((await exportAs("docx", { file, pages: ["a\u0001b & <c> 😀 漢"], spans: [] }, font)).blob));
  assert.equal(back[0], "ab & <c> 😀 漢\n");
  await exportAs("pdf", { file, pages: ["😀 漢 " + "x".repeat(500), "trang hai"], spans: [] }, font);
});
