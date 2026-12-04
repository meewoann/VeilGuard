"""Log in / sign up in a real Chrome. Checks the mode the server is in: closed without an account (REQUIRE_LOGIN = "1", the
default: anyone can sign up, conversations are kept per account) or open chat (REQUIRE_LOGIN = "0").

Run: .venv/bin/python backend/scripts/login_check.py [URL]   (make web-serve, or http://127.0.0.1:8000/ under make dev). No AI is called.
"""
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/"
SHOTS = Path(__file__).resolve().parents[2] / "logs" / "ui"
NDJSON = '{"type":"provider","name":"Test","model":"m"}\n{"type":"delta","text":"xin chào"}\n{"type":"done","truncated":false}\n'


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        ctx = pw.chromium.launch(channel="chrome", args=["--disable-gpu"]).new_context(viewport={"width": 1440, "height": 900})
        p, errors = ctx.new_page(), []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("dialog", lambda d: d.accept())
        ctx.add_init_script("try { localStorage.setItem('veilguard-gpu-guide-hide', '1'); } catch {}")  # the GPU guide would cover the page
        ctx.route("**/api/chat", lambda r: r.fulfill(content_type="application/x-ndjson", body=NDJSON))

        def log_in(name, password):
            p.fill("#username", name)
            p.fill("#password", password)
            if p.locator("#confirm").is_visible():  # signing up
                p.fill("#confirm", password)
            p.keyboard.press("Enter")

        def chat_open(name):
            """After logging in: the landing page greets, the chat is one click away."""
            p.wait_for_url(URL)
            expect(p.locator("[data-account]")).to_contain_text(f"Hello, {name}")
            expect(p.locator("[data-account] a")).to_have_count(0)
            p.screenshot(path=SHOTS / "14-hello.png")
            p.click(".cta a >> nth=1")
            p.wait_for_url(re.compile(r"/chat$"))
            expect(p.locator("#account")).to_contain_text(name)

        if not p.request.get(URL + "api/me").json()["required"]:
            # open: no log in / register links, the chat answers without an account; an existing account can still log in
            p.goto(URL)
            p.wait_for_timeout(1000)  # the page has asked the server
            expect(p.locator("[data-account] a")).to_have_count(0)
            p.screenshot(path=SHOTS / "14-open-landing.png")
            p.click(".cta a >> nth=1")
            p.wait_for_url(re.compile(r"/chat$"))
            p.fill("#input", "xin chào")
            p.keyboard.press("Enter")
            expect(p.locator(".msg.ai").last).to_contain_text("xin chào", timeout=60_000)
            assert p.url.endswith("/chat")
            expect(p.locator("#account")).to_be_hidden()
            p.goto(URL + "login")
            log_in("admin1", "admintest1")
            p.wait_for_url(URL)
            expect(p.locator("[data-account]")).to_contain_text("Hello, admin1")
            p.click("[data-account] button")
            expect(p.locator("[data-account]")).not_to_contain_text("admin1")
            expect(p.locator("[data-account] a")).to_have_count(0)
            assert not errors, errors
            print("login check passed (open chat)")
            return

        # landing -> register: anyone makes an account and is logged in at once; a name is taken only once
        name = f"user{int(time.time()) % 10**8}"
        p.goto(URL)
        p.click("nav a >> nth=1")
        expect(p.locator("#loginTitle")).to_have_text("Create your account")
        log_in(name, "matkhau-dai")
        chat_open(name)
        p.click("#logoutBtn")
        p.wait_for_url(URL)
        p.goto(URL + "login#register")
        log_in(name.upper(), "khac-hoan-toan")
        expect(p.locator("#loginError")).to_contain_text("username is taken")
        p.screenshot(path=SHOTS / "14-register.png")

        # the chat sends visitors to the login page; anonymizing stays open
        p.goto(URL + "chat")
        p.wait_for_url(re.compile(r"/login$"))
        log_in("admin1", "sai")
        expect(p.locator("#loginError")).to_have_text("Wrong username or password.")
        p.screenshot(path=SHOTS / "14-login.png")
        p.goto(URL + "anonymize")
        expect(p.locator("#attachBtn")).to_be_visible()

        # each account has its own conversations in this browser
        p.goto(URL + "login?next=https://evil.example")
        log_in("admin1", "admintest1")
        chat_open("admin1")
        p.fill("#input", "bí mật của admin1")
        p.keyboard.press("Enter")
        expect(p.locator(".msg.ai").last).to_contain_text("xin chào", timeout=60_000)  # a first visit downloads the runtime before it can check the message
        p.screenshot(path=SHOTS / "14-chat-account.png")
        p.reload()
        expect(p.locator("#convList")).to_contain_text("bí mật của admin1")
        p.goto(URL + "login")
        p.wait_for_url(URL)  # already in
        p.goto(URL + "anonymize")
        expect(p.locator("[data-account]")).to_contain_text("Hello, admin1")
        p.goto(URL + "chat")
        p.click("#logoutBtn")
        p.wait_for_url(URL)
        expect(p.locator("[data-account]")).to_contain_text("Đăng nhập")
        p.goto(URL + "chat")
        p.wait_for_url(re.compile(r"/login$"))  # really out
        log_in("admin2", "admintest2")
        chat_open("admin2")
        assert "bí mật của admin1" not in p.content(), "another account's conversation is shown"

        # the session ends while chatting: nothing typed is lost, the way back is one click away
        ctx.unroute("**/api/chat")
        ctx.route("**/api/chat", lambda r: r.fulfill(status=401, json={"error": "login_required", "message": "x"}))
        p.fill("#input", "câu hỏi dở")
        p.keyboard.press("Enter")
        expect(p.locator(".msg.ai").last.locator("a")).to_have_attribute("href", "login", timeout=60_000)
        expect(p.locator("#input")).to_have_value("câu hỏi dở")
        p.goto(URL)
        p.click("[data-account] button")  # log out from the landing page
        expect(p.locator("[data-account]")).to_contain_text("Đăng ký")
        p.reload()
        expect(p.locator("[data-account]")).to_contain_text("Đăng ký")
        for width in (390, 320):
            p.set_viewport_size({"width": width, "height": 800})
            for path in ("login", ""):
                p.goto(URL + path)
                assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth"), (width, path)
                p.screenshot(path=SHOTS / f"14-{path or 'landing'}-{width}.png")
        assert not errors, errors
    print("login check passed")


if __name__ == "__main__":
    main()
