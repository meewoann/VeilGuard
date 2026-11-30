"""Continuous batching over llama.cpp's C API (llama-cpp-python): many prompts decoded in parallel on one GPU. Offline use only."""
import ctypes

from app import ai_llm_gguf  # noqa: F401  (preloads the CUDA 12 runtime llama.cpp links against)
import llama_cpp as L


class BatchLLM:
    def __init__(self, path: str, n_seq: int = 16, n_ctx_seq: int = 2048):
        self.n_seq = n_seq
        mp = L.llama_model_default_params(); mp.n_gpu_layers = 99
        self.model = L.llama_model_load_from_file(path.encode(), mp)
        cp = L.llama_context_default_params()
        cp.n_ctx = n_seq * n_ctx_seq; cp.n_seq_max = n_seq; cp.n_batch = 2048; cp.n_ubatch = 1024
        cp.type_k = cp.type_v = L.GGML_TYPE_Q8_0; cp.flash_attn_type = 1 if hasattr(cp, "flash_attn_type") else 0; cp.kv_unified = True
        self.ctx = L.llama_init_from_model(self.model, cp)
        self.vocab = L.llama_model_get_vocab(self.model)
        self.mem = L.llama_get_memory(self.ctx)
        self.batch = L.llama_batch_init(2048, 0, 1)

    def tokenize(self, s: str) -> list[int]:
        b = s.encode(); buf = (L.llama_token * (len(b) + 8))()
        n = L.llama_tokenize(self.vocab, b, len(b), buf, len(buf), False, True)
        return list(buf[:n])

    def piece(self, tok: int) -> bytes:
        buf = ctypes.create_string_buffer(128)
        n = L.llama_token_to_piece(self.vocab, tok, buf, 128, 0, False)
        return buf.raw[:max(n, 0)]

    def _sampler(self, temp: float, seed: int):
        s = L.llama_sampler_chain_init(L.llama_sampler_chain_default_params())
        if temp:
            L.llama_sampler_chain_add(s, L.llama_sampler_init_top_k(60))
            L.llama_sampler_chain_add(s, L.llama_sampler_init_top_p(.95, 1))
            L.llama_sampler_chain_add(s, L.llama_sampler_init_temp(temp))
            L.llama_sampler_chain_add(s, L.llama_sampler_init_dist(seed))
        else:
            L.llama_sampler_chain_add(s, L.llama_sampler_init_greedy())
        return s

    def run(self, next_job):
        """next_job() -> (key, prompt, max_new, temp) or None when there is nothing to start now; yields (key, text)."""
        held = None
        free, active, seed = list(range(self.n_seq)), {}, 1
        while True:
            b = self.batch; b.n_tokens = 0
            def put(tok, pos, seq, want):
                i = b.n_tokens
                b.token[i] = tok; b.pos[i] = pos; b.n_seq_id[i] = 1; b.seq_id[i][0] = seq; b.logits[i] = want
                b.n_tokens += 1
                return i
            for seq, a in active.items(): a["i"] = put(a["next"], a["pos"], seq, 1); a["pos"] += 1
            while free:
                job = held or next_job(); held = None
                if job is None: break
                key, prompt, max_new, temp = job
                toks = self.tokenize(prompt)
                if len(toks) > 1500: yield key, ""; continue
                if b.n_tokens + len(toks) > 2048: held = job; break
                seq = free.pop(); seed += 1
                for k, t in enumerate(toks): i = put(t, k, seq, int(k == len(toks) - 1))
                active[seq] = {"key": key, "pos": len(toks), "left": max_new, "out": [], "i": i, "s": self._sampler(temp, seed)}
            if not active: return
            assert L.llama_decode(self.ctx, b) == 0, "decode failed"
            for seq in list(active):
                a = active[seq]
                t = L.llama_sampler_sample(a["s"], self.ctx, a["i"])
                a["left"] -= 1
                eog = L.llama_vocab_is_eog(self.vocab, t)
                if not eog: a["out"].append(t); a["next"] = t
                if eog or a["left"] <= 0:
                    L.llama_sampler_free(a["s"]); L.llama_memory_seq_rm(self.mem, seq, -1, -1)
                    del active[seq]; free.append(seq)
                    yield a["key"], b"".join(self.piece(x) for x in a["out"]).decode(errors="ignore")

