// The ONNX NER in JS must find what the PyTorch NER in Python finds (backend/scripts/parity_dump.py).
// Needs frontend/models/ (backend/scripts/export_ner_onnx.py); skipped otherwise.
import assert from "node:assert/strict";
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

import * as T from "@huggingface/transformers";

import { loadNer, NER_MODEL } from "../local/ner.js";
import { nerEntities } from "../local/pipeline.js";

const SRC = new URL("../models/", import.meta.url).pathname;
const DST = join(tmpdir(), "veilguard-models");
const { docs } = JSON.parse(readFileSync(new URL("./parity.json", import.meta.url), "utf8"));

/** Node reads local models from disk, so join the <25 MiB parts back (the browser does it in models.js). */
function assemble() {
  const parts = JSON.parse(readFileSync(join(SRC, "parts.json"), "utf8"));
  for (const sub of ["", "onnx"]) {
    mkdirSync(join(DST, NER_MODEL, sub), { recursive: true });
    for (const f of readdirSync(join(SRC, NER_MODEL, sub), { withFileTypes: true })) {
      if (f.isFile() && !f.name.includes(".part")) copyFileSync(join(SRC, NER_MODEL, sub, f.name), join(DST, NER_MODEL, sub, f.name));
    }
  }
  for (const [path, { n }] of Object.entries(parts)) {
    if (!path.startsWith(`${NER_MODEL}/`) || existsSync(join(DST, path))) continue;
    writeFileSync(join(DST, path), Buffer.concat([...Array(n).keys()].map((i) => readFileSync(join(SRC, `${path}.part${i}`)))));
  }
}

const have = existsSync(join(SRC, "parts.json"));
const key = (e) => `${e.label}|${e.text}|${e.start}|${e.end}`;

for (const dtype of ["fp16"]) {  // the only published variant (see export_ner_onnx.py)
  test(`NER ${dtype} matches PyTorch`, { skip: !have && "no exported model" }, async () => {
    assemble();
    T.env.localModelPath = DST;
    T.env.allowRemoteModels = false;
    const ner = await loadNer(T, { device: "cpu", dtype });
    const diffs = [];
    for (const d of docs) {
      const got = nerEntities(d.text, await ner(d.text));
      const a = new Set(got.map(key)), b = new Set(d.ner.map(key));
      const missing = [...b].filter((x) => !a.has(x)), extra = [...a].filter((x) => !b.has(x));
      if (missing.length || extra.length) diffs.push({ doc: d.name, missing, extra });
      {  // scores match too
        for (const [g, p] of got.map((g) => [g, d.ner.find((p) => key(p) === key(g))])) if (p) assert.ok(Math.abs(g.score - p.score) <= 0.002, key(g));
      }
    }
    await ner.dispose();
    assert.deepEqual(diffs, []);
  });
}
