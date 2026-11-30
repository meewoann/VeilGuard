// Vietnamese NER (ONNX) through Transformers.js. Same model and post-processing as backend/app/ai_ner.py.
// The library is passed in (CDN build in the worker, npm build in Node tests), so this file has no imports of it.
import { aggregateSimple, alignTokens, nerChunks } from "./pipeline.js";

export const NER_MODEL = "NlpHUST/ner-vietnamese-electra-base";

/** -> async (text) => [{group, score, start, end}] with offsets into text, like ai_ner.detect's `found`. */
export async function loadNer(T, { device = "wasm", dtype = "fp16", progress_callback, local_files_only = false } = {}) {
  const tokenizer = await T.AutoTokenizer.from_pretrained(NER_MODEL, { progress_callback, local_files_only });
  const model = await T.AutoModelForTokenClassification.from_pretrained(NER_MODEL, { device, dtype, progress_callback, local_files_only });
  const id2label = model.config.id2label;
  const count = (s) => tokenizer.encode(s, { add_special_tokens: false }).length;

  async function raw(chunk) {
    const tokens = tokenizer.tokenize(chunk);
    const enc = tokenizer(chunk);
    if (enc.input_ids.dims[1] !== tokens.length + 2) throw new Error("NER tokenizer mismatch");
    const { logits } = await model(enc);
    const [, seq, n] = logits.dims, data = logits.data;
    const spans = alignTokens(chunk, tokens);
    const per = [];
    for (let i = 1; i < seq - 1; i++) {  // skip [CLS] / [SEP]
      let best = 0, max = -Infinity, sum = 0;
      for (let j = 0; j < n; j++) if (data[i * n + j] > max) { max = data[i * n + j]; best = j; }
      for (let j = 0; j < n; j++) sum += Math.exp(data[i * n + j] - max);
      const [start, end] = spans[i - 1];
      per.push({ label: id2label[best], score: 1 / sum, start, end });
    }
    return aggregateSimple(per);
  }

  const ner = async (text, onChunk = () => {}) => {
    const found = [], chunks = nerChunks(count, text);
    for (const [i, [off, chunk]] of chunks.entries()) {
      for (const e of await raw(chunk)) found.push({ ...e, start: e.start + off, end: e.end + off });
      onChunk(i + 1, chunks.length);
    }
    return found;
  };
  ner.dispose = () => model.dispose();
  return ner;
}
