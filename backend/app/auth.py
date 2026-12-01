"""`make dev` stand-in for proxy/auth.js: same accounts, same answers. Sessions live in memory."""
import hashlib
import hmac
import json
import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COOKIE, DAYS = "vg_session", 7
ITERATIONS = int(re.search(r"ITERATIONS = ([\d_]+)", (ROOT / "proxy" / "accounts.mjs").read_text()).group(1))
ACCOUNTS = {a["username"]: a for a in json.loads((ROOT / "proxy" / "accounts.json").read_text())}
SESSIONS: dict[str, str] = {}  # ponytail: no expiry and no guess limit, this is the developer's machine; the public site has both


def login(username: str, password: str) -> tuple[str, str] | None:
    """(username, session token), or None."""
    username = username.strip().lower()
    a = ACCOUNTS.get(username, {"salt": "00" * 16, "hash": ""})
    got = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(a["salt"]), ITERATIONS).hex()
    if not hmac.compare_digest(got, a["hash"]):
        return None
    token = secrets.token_hex(32)
    SESSIONS[token] = username
    return username, token
