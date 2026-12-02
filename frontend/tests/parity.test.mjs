// The browser pipeline must give exactly what the Python pipeline gives. Data: backend/scripts/parity_dump.py.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import * as P from "../local/pipeline.js";

const { docs, parse, llm_prompt, prompts, styles, words, plausible } = JSON.parse(readFileSync(new URL("./parity.json", import.meta.url), "utf8"));
const clean = (ents) => ents.map((e) => ({ ...e, sources: [...e.sources] }));

for (const d of docs) {
  test(`${d.name}: rules`, () => {
    assert.deepEqual(clean(P.rulesDetect(d.text, true)), d.rules_names);
    assert.deepEqual(clean(P.rulesDetect(d.text, false)), d.rules_nonames);
  });

  test(`${d.name}: llm chunks + validate`, () => {
    assert.deepEqual(P.llmChunks(d.text, 1200), d.chunks_1200);
    assert.deepEqual(P.llmChunks(d.text, 2400), d.chunks_2400);
    const llm = P.llmChunks(d.text, 1200).flatMap(([off, c]) => P.validate(c, off, d.gold));
    assert.deepEqual(clean(llm), d.llm);
  });

  test(`${d.name}: merge + propagate + flag`, () => {
    const cands = [...d.rules_nonames, ...d.ner, ...d.llm];
    const final = P.flagDisagreements(P.propagate(d.text, P.merge(cands.map(P.stripTitle))));
    assert.deepEqual(clean(final), d.final);
  });

  test(`${d.name}: vault`, () => {
    const vault = new P.Vault();
    assert.equal(vault.clone().mask(d.text, d.final), d.preview);
    const reviewed = P.applyOverrides(d.text, d.final, d.overrides);
    assert.equal(vault.mask(d.text, reviewed), d.masked);
    assert.deepEqual(clean(vault.knownEntities(d.msg)), d.known);
    assert.equal(vault.unmask(d.masked), d.unmasked);
    assert.deepEqual(vault.leaks(d.masked), d.leaks_masked);
    assert.deepEqual(vault.leaks(d.text), d.leaks_raw);
    assert.equal(P.echoReply(d.payload), d.echo);
  });
}

test("llm output parsing", () => {
  for (const { raw, parsed } of parse) assert.deepEqual(P.parse(raw), parsed, raw);
});

test("clicked placeholders stay, text around them is masked", () => {
  const v = new P.Vault();
  v.placeholder("Customer", "Nguyễn Văn Anh");
  const text = "Hỏi [Customer_1] và [Customer_9], bà Trần Thị Bình.", hidden = v.hide(text), s = text.indexOf("[Customer_1]");
  assert.ok(hidden.length === text.length && !hidden.includes("[Customer_1]") && hidden.includes("[Customer_9]"));
  const out = v.outside(text, [P.entity("Customer", "Customer_1", s + 1, s + 11, "llm"), P.entity("Customer", text.slice(s), s, text.length, "ner")]);
  assert.deepEqual(out.map((e) => e.text), ["và [Customer_9], bà Trần Thị Bình"]);
  const masked = v.mask(text, out);
  assert.ok(masked.includes("[Customer_1]") && !masked.includes("Trần Thị Bình"));
});

test("answer language and length; the user's own words", () => {
  for (const [lang, length, prompt] of styles) assert.equal(P.assistantPrompt([{ role: "user", content: "a" }], { lang, length }), prompt);
  for (const c of words) assert.deepEqual(clean(P.maskWords(c.text, c.ents, ["Dự án Sao Mai", "sao mai", "ACME", "Hà Nội", "a+b (c)"])), c.out);
});

test("health and income from the LLM need context, as in Python", () => {
  for (const c of plausible) assert.equal(P.validate(c.text, 0, [[c.label, c.value]]).length > 0, c.keep, `${c.label} ${c.value} in ${c.text}`);
  assert.ok(plausible.some((c) => c.keep) && plausible.some((c) => !c.keep));
});

test("the prompt only speaks of placeholders when there are some", () => {
  for (const [text, prompt] of prompts) assert.equal(P.assistantPrompt([{ role: "user", content: text }]), prompt);
  assert.ok(!prompts[0][1].includes("token") && prompts[1][1].includes("token"));
});

test("unmask ignores the case a model writes", () => {
  const v = new P.Vault();
  v.placeholder("Customer", "Nguyễn Văn Anh");
  assert.equal(v.unmask("[CUSTOMER_1], [customer_1], [CUSTOMER_2]"), "Nguyễn Văn Anh, Nguyễn Văn Anh, [CUSTOMER_2]");
});

test("bad override is rejected", () => {
  assert.throws(() => P.applyOverrides("abc", [], { added: [{ label: "Nope", start: 0, end: 1 }] }));
  assert.throws(() => P.applyOverrides("abc", [], { added: [{ label: "Sensitive", start: 2, end: 9 }] }));
});

test("page offsets", () => {
  const [text, starts] = P.joinPages(["ab", "cde", "f"]);
  assert.equal(text, "ab\n\ncde\n\nf");
  assert.deepEqual(starts, [0, 4, 9]);
  assert.deepEqual([0, 3, 4, 9].map((o) => P.pageOf(starts, o)), [1, 1, 2, 3]);
});

test("the LLM runs on the prompt it was trained on", () => assert.equal(P.LLM_SYSTEM_PROMPT, llm_prompt));
