// Everything tunable about the chat proxy. Each value can be overridden by an environment variable (wrangler.toml
// [vars], `.dev.vars` locally). Model ids and endpoints checked against the providers' docs on 2026-11-30.
// All providers speak the OpenAI Chat Completions format.
const PROVIDERS = {
  groq: { name: "Groq", baseUrl: "https://api.groq.com/openai/v1", model: "openai/gpt-oss-120b", keyVar: "GROQ_API_KEY",
    extra: { reasoning_effort: "low", include_reasoning: false } },
  cerebras: { name: "Cerebras", baseUrl: "https://api.cerebras.ai/v1", model: "gpt-oss-120b", keyVar: "CEREBRAS_API_KEY",
    extra: { reasoning_effort: "low" } },
  gemini: { name: "Gemini", baseUrl: "https://generativelanguage.googleapis.com/v1beta/openai", model: "gemini-3.5-flash-lite",
    keyVar: "GEMINI_API_KEY", extra: { reasoning_effort: "low" } },
};
const num = (v, fallback) => (Number(v) > 0 ? Number(v) : fallback);

export function settings(env) {
  return {
    /** Providers in the order they are tried; one without a key is skipped. */
    providers: (env.CHAT_PROVIDERS || "groq,cerebras,gemini").split(",").map((id) => id.trim()).filter((id) => PROVIDERS[id])
      .map((id) => {
        const p = PROVIDERS[id], up = id.toUpperCase();
        return { id, ...p, baseUrl: env[`${up}_BASE_URL`] || p.baseUrl, model: env[`${up}_MODEL`] || p.model, key: env[p.keyVar] };
      }).filter((p) => p.key),
    accessCode: env.DEMO_ACCESS_CODE || "",
    origins: (env.ALLOWED_ORIGINS || "https://veilguard.pages.dev").split(",").map((s) => s.trim()),
    allowLocalhost: env.ALLOW_LOCALHOST === "1",  // .dev.vars only
    ratePerHour: num(env.RATE_LIMIT_PER_HOUR, 30),
    badCodesPerHour: num(env.BAD_CODES_PER_HOUR, 30),
    maxInputChars: num(env.MAX_INPUT_CHARS, 24000),
    maxOutputTokens: num(env.MAX_OUTPUT_TOKENS, 2048),  // includes the model's (low-effort) reasoning
    timeoutMs: num(env.PROVIDER_TIMEOUT_MS, 15000),     // until the first token; then the same limit between tokens
  };
}
