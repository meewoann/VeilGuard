// Detection + pseudonymization logic, ported 1:1 from backend/app (rules.py, pii.py, mask.py, ai_ner.py,
// ai_llm.py, assistant.py). Pure functions, no model or DOM code: runs in the page, the worker and Node tests.
// frontend/tests/parity.test.mjs checks every function against the Python output on the fixtures.
//
// Python -> JS regex notes: Python's \w, \b and \d are Unicode-aware and JS's are not, so word boundaries are
// written as lookarounds on W; Python's inline (?i:...) is spelled out with ci().

export const LABELS = ["Customer", "IdentityNumber", "Phone", "Email", "BankAccount", "TaxCode", "Address",
  "DateOfBirth", "Health", "Income", "Sensitive"];

const W = "[\\p{L}\\p{N}_]";                       // Python \w
const NOT_AFTER_W = `(?<!${W})`, NOT_BEFORE_W = `(?!${W})`;
const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const ci = (s) => [...s].map((c) => c.toLowerCase() !== c.toUpperCase() ? `[${c.toLowerCase()}${c.toUpperCase()}]` : escapeRe(c)).join("");
const words = (s) => s.split(/\s+/).filter(Boolean);  // Python str.split()
const isUpper = (c) => c !== c.toLowerCase() && c === c.toUpperCase();
const titleCase = (s) => s.toLowerCase().replace(/(^|[^\p{L}])(\p{L})/gu, (_, a, b) => a + b.toUpperCase());
const rstrip = (s, chars) => { let e = s.length; while (e > 0 && chars.includes(s[e - 1])) e--; return s.slice(0, e); };

/** Python str.splitlines(keepends=True). */
export function splitlines(text) {
  const out = [];
  const rx = /\r\n|[\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029]/g;
  let pos = 0, m;
  while ((m = rx.exec(text))) { out.push(text.slice(pos, m.index + m[0].length)); pos = m.index + m[0].length; }
  if (pos < text.length) out.push(text.slice(pos));
  return out;
}

// ------------------------------------------------------------------------------------------------ entity
export const entity = (label, text, start, end, source = "rule", score = 1.0, sources = [], ref = null) =>
  ({ label, text, start, end, source, score, sources, ref });
export const entId = (e) => `${e.start}-${e.end}-${e.label}`;
const overlaps = (a, b) => a.start < b.end && b.start < a.end;

// ------------------------------------------------------------------------------------------------ rules.py
const UP = "A-ZÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬĐÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ";
const LO = "a-zàáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ";
const WORD = `[${UP}][${LO}]+`;
const SURNAMES = "Nguyễn|Trần|Lê|Phạm|Hoàng|Huỳnh|Phan|Vũ|Võ|Đặng|Bùi|Đỗ|Hồ|Ngô|Dương|Lý|Đào|Đoàn|" +
  "Vương|Trịnh|Trương|Lâm|Mai|Tô|Hà|Tạ|Chu|Cao|Lương|Đinh|Quách|Thái|La|Lưu|Kiều|Tăng|" +
  "Châu|Phùng|Doãn|Từ|Triệu|Nghiêm|Âu|Hứa|Khúc|Mạc|Lã|Thân|Tôn|Diệp|Giang|Kim|Lạc|Lò|Quan|Tiêu";
const NAME_STOPLIST = ["Hà Nội", "Hồ Chí Minh", "Hà Giang", "Hà Nam", "Hà Tĩnh", "Cao Bằng", "Lâm Đồng",
  "Lê Lợi", "Trần Hưng Đạo", "Lê Duẩn", "Nguyễn Huệ", "Lý Thường Kiệt", "Phan Đình Phùng",
  "Kim Mã", "Giang Văn Minh", "Mai Dịch"];

// [label, regex source, flags, priority]; group 1 (if any) is the entity span
const PATTERNS = [
  ["Email", `[\\p{L}\\p{N}_.+-]+@[\\p{L}\\p{N}_-]+(?:\\.[\\p{L}\\p{N}_-]+)+`, "", 90],
  ["IdentityNumber", "(?<!\\d)0\\d{2}[0-3]\\d{8}(?!\\d)", "", 80],
  ["IdentityNumber", "(?:CMND|chứng minh nhân dân)(?:\\s*số)?\\s*[:：]?\\s*(\\d{9})(?!\\d)", "i", 85],
  ["IdentityNumber", `(?:hộ chiếu|passport)(?:\\s*số)?\\s*[:：]?\\s*([A-Z]\\d{7,8})${NOT_BEFORE_W}`, "i", 85],
  ["Phone", "(?<![\\d+])(?:\\+?84|0)[35789]\\d(?:[ .-]?\\d){7}(?!\\d)", "", 70],
  ["TaxCode", "(?:MST|mã số thuế)\\s*[:：]?\\s*(\\d{10}(?:-\\d{3})?)(?!\\d)", "i", 75],
  ["BankAccount", "(?:STK|số tài khoản|tài khoản số)\\s*[:：]?\\s*(\\d[\\d ]{6,18}\\d)", "i", 75],
  ["DateOfBirth", "(?:ngày sinh|sinh ngày|DOB)\\s*[:：]?\\s*(\\d{1,2}[/.-]\\d{1,2}[/.-]\\d{4})", "i", 75],
  ["Address", "(?:địa chỉ|thường trú|tạm trú|nơi ở hiện tại|chỗ ở)\\s*[:：]\\s*([^\\n]{5,150})", "i", 60],
  ["Customer", `(?<![${UP}${LO}])(?:${SURNAMES})(?: +${WORD}){1,3}`, "", 50],
].map(([label, src, flags, prio]) => [label, new RegExp(src, `dgu${flags}`), prio]);

export function rulesDetect(text, names = true) {
  const found = [];
  for (const [label, rx, prio] of PATTERNS) {
    if (label === "Customer" && !names) continue;
    rx.lastIndex = 0;
    for (const m of text.matchAll(rx)) {
      let [s, e] = m.length > 1 && m[1] !== undefined ? m.indices[1] : m.indices[0];
      const value = rstrip(text.slice(s, e), " ,.;");
      e = s + value.length;
      if (label === "Customer" && NAME_STOPLIST.some((p) => value.startsWith(p))) continue;
      found.push([prio, e - s, entity(label, value, s, e)]);
    }
  }
  found.sort((a, b) => b[0] - a[0] || b[1] - a[1]);
  const accepted = [];
  for (const [, , ent] of found) if (accepted.every((a) => ent.end <= a.start || ent.start >= a.end)) accepted.push(ent);
  return accepted.sort((a, b) => a.start - b.start);
}

// ------------------------------------------------------------------------------------------------ pii.py
export const UNCERTAIN = 0.3;
const TITLES = "anh|chị|ông|bà|em|cô|chú|bác|cậu|dì|mợ|thím";
const TITLES_CI = TITLES.split("|").map(ci).join("|");
const TITLE_PREFIX = new RegExp(`^(?:${TITLES})\\s+(?=\\S)`, "iu");
const PRIORITY = { user: 5, rule: 4, ner: 3, llm: 2, vault: 1, propagated: 0 };

export function joinPages(pages) {
  const starts = [];
  let pos = 0;
  for (const p of pages) { starts.push(pos); pos += p.length + 2; }
  return [pages.join("\n\n"), starts];
}

/** 1-based page number for a character offset (Python bisect_right). */
export function pageOf(starts, offset) {
  let lo = 0, hi = starts.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (offset < starts[mid]) hi = mid; else lo = mid + 1; }
  return lo;
}

/** Index of the first element for which key(element) >= x (Python bisect_left). */
function bisectLeft(list, x, key) {
  let lo = 0, hi = list.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (key(list[mid]) < x) lo = mid + 1; else hi = mid; }
  return lo;
}
const startOf = (e) => e.start;

export function merge(cands) {
  const byLabel = new Map();  // sorted by start, so overlaps are found without scanning every candidate
  for (const c of [...cands].sort((a, b) => a.start - b.start)) {
    if (!byLabel.has(c.label)) byLabel.set(c.label, { list: [], longest: 0 });
    const g = byLabel.get(c.label);
    g.list.push(c);
    g.longest = Math.max(g.longest, c.end - c.start);
  }
  const agreeing = (e) => {
    const s = new Set(), { list, longest } = byLabel.get(e.label);
    for (let i = bisectLeft(list, e.start - longest, startOf); i < list.length && list[i].start < e.end; i++) {
      const c = list[i];
      if (overlaps(c, e)) for (const x of (c.sources.length ? c.sources : [c.source])) s.add(x);
    }
    return s;
  };
  const keyed = cands.map((e) => [e, agreeing(e).size]);
  keyed.sort(([a, na], [b, nb]) => nb - na || (a.label === "Sensitive") - (b.label === "Sensitive") ||
    (b.end - b.start) - (a.end - a.start) || (PRIORITY[b.source] ?? 0) - (PRIORITY[a.source] ?? 0) || a.start - b.start);
  const accepted = [];  // sorted and disjoint: only the two neighbours can overlap a newcomer
  for (const [e] of keyed) {
    const i = bisectLeft(accepted, e.start, startOf);
    if (!accepted.slice(Math.max(i - 1, 0), i + 1).some((a) => overlaps(e, a))) accepted.splice(i, 0, e);
  }
  return accepted.map((a) => ({ ...a, sources: [...agreeing(a)].sort() }));
}

function* occurrences(text, value, label) {
  const rx = new RegExp(`${NOT_AFTER_W}${escapeRe(value)}${NOT_BEFORE_W}`, label === "Customer" ? "giu" : "gu");
  for (const m of text.matchAll(rx)) yield [m.index, m.index + m[0].length];
}

const titleGiven = (given) => new RegExp(`${NOT_AFTER_W}(?:${TITLES_CI})\\s+(${escapeRe(given)})${NOT_BEFORE_W}`, "gu");

export function propagate(text, ents) {
  const fullNames = new Map();
  for (const e of ents) {
    const w = words(e.text);
    if (e.label === "Customer" && w.length >= 2) {
      const k = titleCase(w[w.length - 1]);
      if (!fullNames.has(k)) fullNames.set(k, e.ref || e.text);
    }
  }
  const out = [];
  const places = new Map();  // (label, text) -> where else it stands
  const seen = new Set();    // a repeated value is inferred once per place, however often it was found
  for (let e of ents) {
    if (e.label === "Customer" && words(e.text).length === 1 && fullNames.has(e.text)) e = { ...e, ref: fullNames.get(e.text) };
    out.push(e);
    const key = `${e.label}\u0000${e.text}`;
    if (!places.has(key)) places.set(key, [...occurrences(text, e.text, e.label)]);
    for (const [s, t] of places.get(key)) {
      const at = `${e.label}:${s}:${t}`;
      if ((s === e.start && t === e.end) || seen.has(at)) continue;
      seen.add(at);
      out.push(entity(e.label, text.slice(s, t), s, t, "propagated", e.score, [], e.ref || e.text));
    }
  }
  for (const [given, full] of fullNames) {
    for (const m of text.matchAll(titleGiven(given))) {
      const s = m.index + m[0].length - m[1].length;
      out.push(entity("Customer", m[1], s, s + m[1].length, "propagated", 0.8, [], full));
    }
  }
  return merge(out);
}

export function stripTitle(e) {
  const m = e.label === "Customer" ? TITLE_PREFIX.exec(e.text) : null;
  return m ? { ...e, text: e.text.slice(m[0].length), start: e.start + m[0].length } : e;
}

export const flagDisagreements = (ents) =>
  ents.map((e) => e.label === "Address" && e.sources.length === 1 && e.sources[0] === "ner" ? { ...e, score: UNCERTAIN } : e);

export class DeadlineExceeded extends Error {}

/** pii.detect: ner(text) -> raw NER spans, llm(text, deadline) -> validated LLM entities (both optional, async). */
export async function detect(text, { ner = null, llm = null, deadline = null } = {}) {
  const layers = ["rule"], warnings = [];
  let cands = rulesDetect(text, ner === null);
  if (ner !== null) { cands = cands.concat(nerEntities(text, await ner(text))); layers.push("ner"); }
  let deep = false;
  if (llm !== null) {
    try { cands = cands.concat(await llm(text, deadline)); layers.push("llm"); deep = true; }
    catch (e) {
      if (e instanceof DeadlineExceeded) warnings.push(e.message);
      else { console.error("llm layer failed", e.name); warnings.push(`Lớp LLM lỗi (${e.name || "Error"}), chỉ có kết quả fast`); }
    }
  }
  let ents = propagate(text, merge(cands.map(stripTitle)));
  if (deep) ents = flagDisagreements(ents);
  return [ents, { mode: deep ? "deep" : "fast", layers, warnings }];
}

// ------------------------------------------------------------------------------------------------ ai_ner.py
export const NER_MAX_TOKENS = 400;
const HOUSE_LEVEL = new RegExp(`\\d|${NOT_AFTER_W}(số|ngõ|ngách|hẻm|kiệt|tổ|thôn|ấp|xóm|bản)${NOT_BEFORE_W}`, "iu");
const WARD_LEVEL = new RegExp(`${NOT_AFTER_W}(phường|xã|thị trấn)${NOT_BEFORE_W}`, "iu");
const LOC_JOIN = /^[ \t]*,?[ \t]*$/;

/** Line-aligned [offset, chunk] pieces of at most NER_MAX_TOKENS tokens; countTokens(str) -> number. */
export function nerChunks(countTokens, text) {
  const out = [];
  let start = 0, cur = "", pos = 0;
  for (const line of splitlines(text)) {
    if (cur && countTokens(cur + line) > NER_MAX_TOKENS) { out.push([start, cur]); start = pos; cur = ""; }
    if (!cur && countTokens(line) > NER_MAX_TOKENS) {
      for (let i = 0; i < line.length; i += 800) out.push([pos + i, line.slice(i, i + 800)]);
      start = pos + line.length;
    } else cur += line;
    pos += line.length;
  }
  if (cur) out.push([start, cur]);
  return out;
}

// BERT pre-tokenizer: whitespace splits words, every punctuation char is its own word.
const BERT_PUNCT = /[\p{P}!-\/:-@\[-`{-~]/u;
const isSpace = (c) => /\s/u.test(c);
const isControl = (c) => /[\p{Cc}\p{Cf}]/u.test(c) && !/[\t\n\r]/.test(c);

/** Character offsets of WordPiece tokens in `text` (Transformers.js gives no offset mapping). The NER tokenizer is
 * cased and keeps accents, so every token except [UNK] is a verbatim substring; [UNK] covers one whole word. */
export function alignTokens(text, tokens, unk = "[UNK]") {
  const spans = [];
  let pos = 0;
  for (const tok of tokens) {
    const cont = tok.startsWith("##");
    if (!cont) while (pos < text.length && (isSpace(text[pos]) || isControl(text[pos]))) pos++;
    if (tok === unk) {
      const s = pos;
      if (pos < text.length && BERT_PUNCT.test(text[pos])) pos++;
      else while (pos < text.length && !isSpace(text[pos]) && !BERT_PUNCT.test(text[pos])) pos++;
      spans.push([s, pos]);
      continue;
    }
    const piece = cont ? tok.slice(2) : tok;
    if (!text.startsWith(piece, pos)) throw new Error(`token alignment failed at ${pos}`);
    spans.push([pos, pos + piece.length]);
    pos += piece.length;
  }
  return spans;
}

/** HF token-classification aggregation_strategy="simple": [{label, score, start, end}] per token -> groups. */
export function aggregateSimple(tokens) {
  const tag = (l) => l.startsWith("B-") ? ["B", l.slice(2)] : l.startsWith("I-") ? ["I", l.slice(2)] : ["I", l];
  const groups = [];
  let cur = [];
  const flush = () => {
    if (!cur.length) return;
    groups.push({ group: tag(cur[0].label)[1], score: cur.reduce((s, t) => s + t.score, 0) / cur.length,
      start: cur[0].start, end: cur[cur.length - 1].end });
  };
  for (const t of tokens) {
    if (cur.length) {
      const [bi, tg] = tag(t.label), [, lastTg] = tag(cur[cur.length - 1].label);
      if (tg === lastTg && bi !== "B") { cur.push(t); continue; }
      flush();
    }
    cur = [t];
  }
  flush();
  return groups.filter((g) => g.group !== "O");
}

const round3 = (x) => Math.round(x * 1000) / 1000;

/** ai_ner.detect post-processing: raw spans (offsets into `text`) -> Customer/Address entities. */
export function nerEntities(text, found) {
  const ents = [];
  for (const e of found) {
    const span = text.slice(e.start, e.end);
    if (e.group === "PERSON" && span.length >= 2 && isUpper(span[0])) ents.push(entity("Customer", span, e.start, e.end, "ner", round3(e.score)));
  }
  const runs = [];
  for (const e of found.filter((e) => e.group === "LOCATION").sort((a, b) => a.start - b.start)) {
    const last = runs.length && runs[runs.length - 1];
    if (last && LOC_JOIN.test(text.slice(last[last.length - 1].end, e.start))) last.push(e);
    else runs.push([e]);
  }
  for (const run of runs) {
    const s = run[0].start, t = run[run.length - 1].end, span = text.slice(s, t);
    if (HOUSE_LEVEL.test(span) || (run.length >= 2 && WARD_LEVEL.test(span))) {
      ents.push(entity("Address", span, s, t, "ner", round3(Math.min(...run.map((e) => e.score)))));
    }
  }
  return ents;
}

// ------------------------------------------------------------------------------------------------ ai_llm.py
// The browser runs Qwen3-0.6B fine-tuned for this task (backend/distill/): same output format as the server's prompt v6, but the
// task is in the weights, so the prompt is short. It must stay identical to the training prompt (backend/distill/prompt.py).
export const LLM_SYSTEM_PROMPT = `Liệt kê mọi thông tin nhạy cảm của cá nhân trong văn bản, mỗi dòng một mục dạng "Nhãn: đoạn chép nguyên văn". Không có thì trả lời: KHÔNG
Nhãn: Customer, IdentityNumber, Phone, Email, BankAccount, TaxCode, Address, DateOfBirth, Health, Income`;
export const LLM_MODEL = "VeilGuard/Qwen3-0.6B-PII-v2";
export const LLM_CHUNK_CHARS = 2400;  // profile "fast" (line format)
export const LLM_MAX_NEW_TOKENS = 700;

const OBJ = /\{\s*"label"\s*:\s*"((?:[^"\\]|\\.)*)"\s*,\s*"text"\s*:\s*"((?:[^"\\]|\\.)*)"\s*\}/g;
const LINE = /^\s*(?:[-*]\s*)?([A-Za-z]+)\s*:\s*(.+?)\s*$/gm;
const FORMAT = {
  IdentityNumber: /^(\d{9}|\d{12}|[A-Z]\d{7,8})$/,
  Phone: /^\+?\d{9,12}$/,
  Email: /^[\p{L}\p{N}_.+-]+@[\p{L}\p{N}_-]+(\.[\p{L}\p{N}_-]+)+$/u,
  BankAccount: /^\d{6,20}$/,
  TaxCode: /^\d{10}(-\d{3})?$/,
  DateOfBirth: new RegExp(`\\d{1,2}[/.-]\\d{1,2}[/.-]\\d{2,4}|${NOT_AFTER_W}(19|20)\\d{2}${NOT_BEFORE_W}`, "u"),
};
const COMPACT = new Set(["IdentityNumber", "Phone", "BankAccount"]);
const stripChars = (s, chars) => { let a = 0, b = s.length; while (a < b && chars.includes(s[a])) a++; while (b > a && chars.includes(s[b - 1])) b--; return s.slice(a, b); };

/** [[label, text]] or null if nothing parseable came back. */
export function parse(raw) {
  const found = [];
  for (const m of raw.matchAll(OBJ)) {
    try { found.push([JSON.parse(`"${m[1]}"`), JSON.parse(`"${m[2]}"`)]); } catch { /* skip malformed */ }
  }
  if (found.length || raw.includes('"entities"')) return found;
  for (const m of raw.matchAll(LINE)) found.push([m[1], stripChars(m[2].trim(), '"“”')]);
  if (found.length || raw.trim().toUpperCase().startsWith("KHÔNG")) return found;
  return null;
}

// A model may merge several values into one item; if the whole item isn't verbatim, each verbatim part counts.
const LIST_SEP = new RegExp(`\\s*(?:[,;]|${NOT_AFTER_W}và${NOT_BEFORE_W})\\s*`, "u");

// Health and Income only the LLM can see (ai_llm.py plausible): a health item needs a medical word close by, an income item a number or
// a money word. The small model loops on text it was not trained on (an English CV) and calls "AI models" health.
const CONTEXT = 160;
const MEDICAL_VI = "bệnh|viện|khám|chẩn đoán|điều trị|chữa|thuốc|viêm|ung thư|khối u|bướu|u|đau|sốt|mổ|phẫu thuật|sức khỏe|sức khoẻ|bác sĩ|y tế|bhyt|tiền sử|triệu chứng|hội chứng|khuyết tật|thương tật|mang thai|thai|sinh con|dự sinh|sảy thai|tâm lý|trầm cảm|tâm thần|lo âu|nghiện|ma túy|cai nghiện|hiv|xét nghiệm|dị ứng|huyết áp|tiểu đường|đái tháo đường|gãy|chấn thương|tai nạn|liệt|mù|khiếm thị|khiếm thính|điếc|câm|suy|phổi|gan|thận|máu|não|rối loạn|hen|lao|đột quỵ|phục hồi chức năng|ốm|giám định|thị lực|tự tử|tự làm đau|nhịp tim|ăn uống|béo phì|say rượu|nghỉ ốm|nằm viện|nhập viện|ra viện|xuất viện";
const MEDICAL_EN = "hospital|clinic|doctor|physician|diagnos|treatment|treated|disease|illness|sick|medical|medicine|medication|surger|injur|fractur|cancer|tumou?r|diabet|blood|pregnan|disabilit|therap|symptom|patient|mental health|depress|anxiety|allerg|hiv|asthma|infect|wheelchair|pain|chronic|inpatient|outpatient";
const MEDICAL = new RegExp(`${NOT_AFTER_W}(?:(?:${MEDICAL_VI})${NOT_BEFORE_W}|(?:${MEDICAL_EN}))`, "iu");
const MONEY = /\d|triệu|tỷ|nghìn|ngàn|đồng|vnd|usd|\$|củ|lương|thu nhập|salary|income|wage|per month|\/tháng|mỗi tháng|một tháng/iu;
export function plausible(chunk, start, end, label) {
  if (label === "Income") return MONEY.test(chunk.slice(start, end));
  if (label === "Health") return MEDICAL.test(chunk.slice(Math.max(0, start - CONTEXT), end + CONTEXT));
  return true;
}

export function validate(chunk, offset, items) {
  const out = [];
  for (let [label, item] of items) {
    item = item.trim();
    const parts = chunk.includes(item) ? [item] : item.split(LIST_SEP).filter(Boolean);
    for (let text of parts) {
      if (text.length < 2 || !chunk.includes(text)) continue;
      let lb = label;
      if (!LABELS.includes(lb)) lb = "Sensitive";
      else if (FORMAT[lb]) {
        const probe = COMPACT.has(lb) ? text.replace(/[\s.\-]/g, "") : text;
        if (!FORMAT[lb].test(probe)) lb = "Sensitive";
      }
      for (let i = chunk.indexOf(text); i !== -1; i = chunk.indexOf(text, i + text.length)) {
        if (plausible(chunk, i, i + text.length, lb)) out.push(entity(lb, text, offset + i, offset + i + text.length, "llm", 0.9));
      }
    }
  }
  return out;
}

export function llmChunks(text, size = LLM_CHUNK_CHARS) {
  const lines = [];
  let pos = 0;
  for (let line of splitlines(text)) {
    while (line.length > size) { lines.push([pos, line.slice(0, size)]); pos += size; line = line.slice(size); }
    lines.push([pos, line]);
    pos += line.length;
  }
  const out = [];
  let cur = [];
  for (const item of lines) {
    if (cur.length && cur.reduce((n, [, t]) => n + t.length, 0) + item[1].length > size) {
      out.push(cur);
      cur = cur.length > 1 ? [cur[cur.length - 1]] : [];
    }
    cur.push(item);
  }
  const last = out.length && out[out.length - 1];
  if (cur.length && !(last && cur.length === 1 && last[last.length - 1] === cur[0])) out.push(cur);
  return out.map((c) => [c[0][0], c.map(([, t]) => t).join("")]).filter(([, t]) => t.trim());
}

/** _Detector.detect: every chunk is read by the model; generate(chunk) -> raw model output (async). */
export async function llmDetect(text, generate, deadline = null, size = LLM_CHUNK_CHARS, onChunk = () => {}) {
  const pieces = llmChunks(text, size);
  let ents = [], parseFail = 0;
  for (let i = 0; i < pieces.length; i++) {
    if (deadline !== null && performance.now() > deadline) throw new DeadlineExceeded(`deep scan quá thời gian (${i}/${pieces.length} đoạn)`);
    const [off, chunk] = pieces[i];
    const items = parse(await generate(chunk));
    if (items === null) parseFail++;
    else ents = ents.concat(validate(chunk, off, items));
    onChunk(i + 1, pieces.length);
  }
  if (parseFail) console.warn(`llm_parse_fail chunks=${parseFail}/${pieces.length}`);  // count only, never content
  return ents;
}

// ------------------------------------------------------------------------------------------------ mask.py
export const PLACEHOLDER = /\[([A-Za-z]+)_(\d+)\]/g;
const NUMERIC = new Set(["Phone", "IdentityNumber", "BankAccount", "TaxCode"]);
const normalize = (label, value) => NUMERIC.has(label) ? value.replace(/[\s.\-]/g, "") : words(value).join(" ").toLowerCase();

/** Entities without the parts that lie in spans (ascending); what is left of them stays. */
function cutOut(text, entities, spans) {
  const alnum = (c) => /[\p{L}\p{N}]/u.test(c);
  return entities.flatMap((e) => {
    const hits = spans.filter(([s, t]) => s < e.end && e.start < t);
    if (!hits.length) return [e];
    const from = [e.start, ...hits.map((h) => h[1])], to = [...hits.map((h) => h[0]), e.end];
    return from.flatMap((a, i) => {
      let b = to[i];
      while (a < b && !alnum(text[a])) a++;
      while (b > a && !alnum(text[b - 1])) b--;
      return a < b ? [entity(e.label, text.slice(a, b), a, b, e.source, e.score, e.sources)] : [];
    });
  });
}

/** The user's own words (settings), always masked: entities (merged) plus every place a word occurs that they do not cover. */
export function maskWords(text, entities, words) {
  let spans = words.flatMap((w) => [...text.matchAll(new RegExp(`${NOT_AFTER_W}${escapeRe(w)}${NOT_BEFORE_W}`, "giu"))].map((m) => [m.index, m.index + m[0].length]))
    .filter(([s, t]) => !entities.some((e) => e.start <= s && t <= e.end)).sort((a, b) => a[0] - b[0] || b[1] - a[1]);
  spans = spans.reduce((out, [s, t]) => {  // words that overlap each other are one
    const last = out.at(-1);
    if (last && s < last[1]) last[1] = Math.max(last[1], t); else out.push([s, t]);
    return out;
  }, []);
  return [...cutOut(text, entities, spans), ...spans.map(([s, t]) => entity("Sensitive", text.slice(s, t), s, t, "user", 1.0, ["user"]))].sort((a, b) => a.start - b.start);
}

export class Vault {
  constructor() { this.byKey = new Map(); this.byPh = new Map(); this.forms = new Map(); this.counters = new Map(); }

  clone() {
    const v = new Vault();
    v.byKey = new Map(this.byKey); v.byPh = new Map(this.byPh); v.counters = new Map(this.counters);
    v.forms = new Map([...this.forms].map(([k, s]) => [k, new Set(s)]));
    return v;
  }

  placeholder(label, value, ref = null) {
    const canonical = ref || value, key = `${label}\u0000${normalize(label, canonical)}`;
    if (!this.byKey.has(key)) {
      const n = (this.counters.get(label) || 0) + 1;
      this.counters.set(label, n);
      const ph = `[${label}_${n}]`;
      this.byKey.set(key, ph);
      this.byPh.set(ph, canonical);
    }
    const ph = this.byKey.get(key);
    if (!this.forms.has(ph)) this.forms.set(ph, new Set());
    this.forms.get(ph).add(value);
    return ph;
  }

  mask(text, entities) {
    const ents = [...entities].sort((a, b) => a.start - b.start);
    const phs = ents.map((e) => this.placeholder(e.label, e.text, e.ref));
    let out = "", pos = 0;
    ents.forEach((e, i) => { out += text.slice(pos, e.start) + phs[i]; pos = e.end; });  // spans never overlap (merge, applyOverrides)
    return out + text.slice(pos);
  }

  unmask(text) {
    const known = new Map([...this.byPh].map(([ph, v]) => [ph.toLowerCase(), v]));  // models sometimes write [CUSTOMER_1]
    return text.replace(PLACEHOLDER, (m) => known.get(m.toLowerCase()) ?? m);
  }

  /** The placeholders of this conversation blanked, same length: what the detectors see of a typed message. */
  hide(text) { return text.replace(PLACEHOLDER, (m) => this.byPh.has(m) ? "…".repeat(m.length) : m); }

  /** Entities with the placeholders of this conversation cut out: a token stays as it is, anything found around it is still masked. */
  outside(text, entities) {
    return cutOut(text, entities, [...text.matchAll(PLACEHOLDER)].filter((m) => this.byPh.has(m[0])).map((m) => [m.index, m.index + m[0].length]));
  }

  knownEntities(text) {
    const out = [];
    for (const [ph, forms] of this.forms) {
      const label = ph.match(/^\[([A-Za-z]+)_/)[1];
      for (const form of forms) {
        let rx, group;
        if (words(form).length >= 2 || label !== "Customer") {
          rx = new RegExp(`${NOT_AFTER_W}${escapeRe(form)}${NOT_BEFORE_W}`, label === "Customer" ? "giu" : "gu"); group = 0;
        } else { rx = titleGiven(form); group = 1; }
        for (const m of text.matchAll(rx)) {
          const s = group ? m.index + m[0].length - m[1].length : m.index;
          out.push(entity(label, m[group], s, s + m[group].length, "vault", 1.0, [], this.byPh.get(ph)));
        }
      }
    }
    return out;
  }

  leaks(text) {
    const found = new Set();
    for (const [ph, forms] of this.forms) {
      const label = ph.match(/^\[([A-Za-z]+)_/)[1];
      for (const form of forms) {
        if (words(form).length < 2 && !/[\p{Nd}@]/u.test(form)) continue;
        const rx = new RegExp(`${NOT_AFTER_W}${escapeRe(form)}${NOT_BEFORE_W}`, label === "Customer" ? "iu" : "u");
        if (rx.test(text)) found.add(label);
      }
    }
    return [...found].sort();
  }
}

export function applyOverrides(text, entities, overrides) {
  if (!overrides) return entities;
  const disabled = new Set(overrides.disabled || []);
  let out = entities.filter((e) => !disabled.has(entId(e)));
  for (const a of overrides.added || []) {
    const { start: s, end: t, label } = a;
    if (!(Number.isInteger(s) && Number.isInteger(t) && 0 <= s && s < t && t <= text.length && LABELS.includes(label))) {
      throw new Error(`override không hợp lệ: ${JSON.stringify(a)}`);
    }
    out = out.filter((e) => !(e.start < t && s < e.end));
    out.push(entity(label, text.slice(s, t), s, t, "user"));
  }
  return out.sort((a, b) => a.start - b.start);
}

// ------------------------------------------------------------------------------------------------ assistant.py
const ASSISTANT_PROMPT = `Bạn là trợ lý AI. Trong văn bản người dùng gửi, thông tin nhạy cảm (nếu có) đã được thay bằng token dạng [Nhãn_Số].
- Viết thư, biểu mẫu thì điền token của người, số liệu trong tài liệu, ví dụ người nhận thư. Thông tin không có token thì để trong ngoặc tròn: (địa chỉ). Không tự tạo token mới.
- Người đang chat không phải người trong tài liệu: không dùng token để chào họ.
- Giữ nguyên các token khi nhắc đến (không dịch, không sửa, không đoán giá trị thật).
- Cùng một token luôn chỉ cùng một đối tượng.
- Không yêu cầu người dùng cung cấp giá trị thật.`;
const PLAIN_PROMPT = "Bạn là trợ lý AI.";
const ANSWER_LANG = { vi: "tiếng Việt", en: "tiếng Anh", auto: "ngôn ngữ của câu hỏi cuối cùng" };
/** Placeholders are only explained when there are some: a model told about them greets people with [Customer_1]. */
export const assistantPrompt = (messages, { lang = "vi", length = "short" } = {}) =>
  (messages.some((m) => m.content.search(PLACEHOLDER) >= 0) ? `${ASSISTANT_PROMPT}\n` : `${PLAIN_PROMPT} `) +
  `Trả lời ${length === "detailed" ? "chi tiết, đầy đủ" : "ngắn gọn"} bằng ${ANSWER_LANG[lang]}.`;
const DOC = /<tài liệu>\n([\s\S]*?)\n<\/tài liệu>/;

export function echoReply(payload) {
  const last = payload.messages[payload.messages.length - 1].content;
  const doc = DOC.exec(last);
  const question = last.split("</tài liệu>").pop().trim();
  const tokens = new Map();
  for (const m of payload.messages) {
    for (const t of m.content.matchAll(PLACEHOLDER)) {
      if (!tokens.has(t[1])) tokens.set(t[1], []);
      if (!tokens.get(t[1]).includes(t[0])) tokens.get(t[1]).push(t[0]);
    }
  }
  const lines = ["_(AI giả lập, chế độ echo: tôi chỉ nhắc lại những gì gateway đã gửi cho tôi.)_", ""];
  if (doc) lines.push(`Tôi nhận được một tài liệu dài ${[...doc[1]].length} ký tự.`);
  lines.push(`Câu hỏi bạn gửi: “${question}”`);
  if (tokens.size) {
    lines.push("", "Mọi thông tin nhạy cảm tôi thấy đều đã bị thay bằng mã:");
    for (const [label, v] of tokens) lines.push(`- **${label}**: ${v.join(", ")}`);
  } else lines.push("Tin nhắn không chứa mã thay thế nào.");
  lines.push("", "Tôi không thấy họ tên, số giấy tờ, số điện thoại hay bệnh án thật nào. " +
    "Bấm “Hiện dữ liệu thật” để VeilGuard đổi các mã về giá trị thật, ngay trên máy của bạn.");
  return lines.join("\n");
}

export const echoPieces = (text) => text.match(/\S+\s*/gu) || [];
