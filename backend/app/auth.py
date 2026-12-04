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
USERNAME = re.compile(re.search(r"USERNAME = /(.+?)/,", (ROOT / "proxy" / "auth.js").read_text()).group(1))
MIN_PASSWORD = int(re.search(r"MIN_PASSWORD = (\d+)", (ROOT / "proxy" / "auth.js").read_text()).group(1))


def _session(username: str) -> tuple[str, str]:
    token = secrets.token_hex(32)
    SESSIONS[token] = username
    return username, token


def register(username: str, password: str) -> tuple[str, str] | str:
    """(username, session token) of a new account (kept in memory until the server stops), or the refusal code."""
    username = username.strip().lower()
    if not USERNAME.fullmatch(username):
        return "bad_username"
    if not MIN_PASSWORD <= len(password) <= 200:
        return "weak_password"
    if username in ACCOUNTS:
        return "username_taken"
    salt = secrets.token_hex(16)
    ACCOUNTS[username] = {"username": username, "salt": salt, "hash": hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()}
    return _session(username)


def login(username: str, password: str) -> tuple[str, str] | None:
    """(username, session token), or None."""
    username = username.strip().lower()
    a = ACCOUNTS.get(username, {"salt": "00" * 16, "hash": ""})
    got = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(a["salt"]), ITERATIONS).hex()
    if not hmac.compare_digest(got, a["hash"]):
        return None
    return _session(username)
