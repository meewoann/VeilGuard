// Everything tunable about the chat proxy. Each value can be overridden by an environment variable (wrangler.toml
// [vars], `.dev.vars` locally). Model ids and endpoints checked against the providers' docs on 2026-11-30.
// All providers speak the OpenAI Chat Completions format.
const OPENROUTER = { name: "OpenRouter", baseUrl: "https://openrouter.ai/api/v1", keyVar: "OPENROUTER_API_KEY", tokensParam: "max_tokens" };
const PROVIDERS = {
  // free models, two privacy classes: the first only routes to endpoints that do not store or train on prompts
  openrouter: { ...OPENROUTER, model: "google/gemma-4-31b-it:free", extra: { models: ["google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free"],
    provider: { data_collection: "deny" }, reasoning: { effort: "low", exclude: true } } },
  // NVIDIA's free endpoints may train on prompts (OpenRouter refuses them with data_collection: "deny")
  nemotron: { ...OPENROUTER, model: "nvidia/nemotron-3-ultra-550b-a55b:free", extra: { reasoning: { effort: "low", exclude: true } } },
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
    providers: (env.CHAT_PROVIDERS || "openrouter,gemini,nemotron,groq,cerebras").split(",").map((id) => id.trim()).filter((id) => PROVIDERS[id])
      .map((id) => {
        const p = PROVIDERS[id], up = id.toUpperCase();
        const model = env[`${up}_MODEL`] || p.model, extra = { ...p.extra };
        if (model !== p.model) delete extra.models;  // an overridden model replaces the built-in fallback list
        return { id, ...p, extra, baseUrl: env[`${up}_BASE_URL`] || p.baseUrl, model, key: env[p.keyVar] };
      }).filter((p) => p.key),
    accessCode: env.DEMO_ACCESS_CODE || "",
    requireCode: env.REQUIRE_ACCESS_CODE !== "0",  // chat only; the DPO page always needs the code
    requireLogin: env.REQUIRE_LOGIN !== "0",      // chat only
    origins: (env.ALLOWED_ORIGINS || "https://veilguard.pages.dev").split(",").map((s) => s.trim()),
    allowLocalhost: env.ALLOW_LOCALHOST === "1",  // .dev.vars only
    ratePerHour: num(env.RATE_LIMIT_PER_HOUR, 30),
    ownPerHour: num(env.OWN_LIMIT_PER_HOUR, 120),  // with the user's own API key
    ownTimeoutMs: num(env.OWN_TIMEOUT_MS, 45000),  // reasoning models think before the first word
    badCodesPerHour: num(env.BAD_CODES_PER_HOUR, 30),
    registersPerHour: num(env.REGISTERS_PER_HOUR, 5),  // new accounts per IP
    maxInputChars: num(env.MAX_INPUT_CHARS, 24000),
    maxOutputTokens: num(env.MAX_OUTPUT_TOKENS, 2048),  // includes the model's (low-effort) reasoning
    timeoutMs: num(env.PROVIDER_TIMEOUT_MS, 15000),     // until the first token; then the same limit between tokens
  };
}
