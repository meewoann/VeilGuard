"""The app's settings in a real Chrome: own API key, answer style, words always masked, deep scan only, history, self-check.

Run: .venv/bin/python backend/scripts/settings_check.py [URL]   (make web-serve). The proxy is stubbed: no AI is called.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
from prefs_check import CONTRAST, FX, LEFT, SHOTS, TEXTS  # noqa: E402

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/"
KEY = "sk-test-KEY-12345678"
NDJSON = '{"type":"provider","name":"Test","model":"m"}\n{"type":"delta","text":"ok"}\n{"type":"done","truncated":false}\n'
ME = {"required": True, "username": "alice", "limit": 30, "left": 27, "providers": [{"id": "openrouter", "name": "OpenRouter", "model": "google/gemma-4-31b-it:free"}, {"id": "gemini", "name": "Gemini", "model": "gemini-3.5-flash-lite"}]}


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        ctx = pw.chromium.launch(channel="chrome", args=["--disable-gpu"]).new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
        ctx.add_init_script("try { localStorage.setItem('veilguard-gpu-guide-hide', '1'); } catch {}")
        me, sent, models = dict(ME), [], [{"status": 422, "json": {"error": "own_key", "message": "Nhà cung cấp của bạn từ chối API key"}}]
        ctx.route("**/api/me", lambda r: r.fulfill(json=me))
        ctx.route("**/api/chat", lambda r: (sent.append(json.loads(r.request.post_data)), r.fulfill(content_type="application/x-ndjson", body=NDJSON)))
        ctx.route("**/api/models", lambda r: r.fulfill(**models[0]))
        ctx.route("**/api/logout", lambda r: r.fulfill(json={"username": None}))
        p, errors, others = ctx.new_page(), [], []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("dialog", lambda d: d.accept())
        p.on("request", lambda r: others.append(f"{r.url} {r.post_data or ''}") if not r.url.endswith(("/api/chat", "/api/models")) else None)

        def tab(name):
            if not p.locator("#settingsDlg").is_visible():
                p.locator("[data-settings]").first.click()
            p.click(f"#tab-{name}")
            expect(p.locator(f"#panel-{name}")).to_be_visible()

        def pick(name, value):
            p.locator(f"#settingsDlg label:has(input[data-pref={name}][value={value}])").click()

        def done():
            p.locator("#settingsDlg .done-btn").last.click()
            expect(p.locator("#settingsDlg")).to_be_hidden()

        def ask(text):
            n = len(sent)
            p.fill("#input", text)
            p.keyboard.press("Enter")
            expect(p.locator(".msg.ai").last.locator(".reveal")).to_be_visible(timeout=60_000)
            assert len(sent) == n + 1
            return sent[-1]

        p.goto(URL + "chat")
        expect(p.locator("#account")).to_contain_text("alice")
        expect(p.locator("#status")).to_contain_text("Sẵn sàng", timeout=120_000)

        # defaults: the request is what it always was
        assert set(ask("xin chào")) == {"messages", "scan"}

        # provider: one of the team's, then the user's own
        # the user's own API chosen but incomplete: said before anything is sent, with the way to fix it
        tab("ai")
        p.select_option("#provider", "own")
        done()
        n = len(sent)
        p.fill("#input", "chưa có key")
        p.keyboard.press("Enter")
        expect(p.locator(".msg.ai").last).to_contain_text("chưa nhập API key")
        assert len(sent) == n
        p.click(".msg.ai .open-settings")
        expect(p.locator("#panel-ai")).to_be_visible()
        p.fill("#ownKey", KEY)
        done()
        p.locator("#input").press("Enter")
        expect(p.locator(".msg.ai").last).to_contain_text("chưa chọn model")
        p.evaluate("() => { const k = Object.keys(sessionStorage).find((k) => k.startsWith('veilguard.ownkey.')); sessionStorage.removeItem(k); }")  # the tab was closed
        p.locator("#input").press("Enter")
        expect(p.locator(".msg.ai").last).to_contain_text("đã mất khi đóng tab")
        assert len(sent) == n
        p.evaluate("() => VG.set('lang', 'en')")
        expect(p.locator(".msg.ai").last).to_contain_text("cleared when the tab closed")
        expect(p.locator(".msg.ai .open-settings").last).to_have_text("Open Settings")
        p.evaluate("() => VG.set('lang', 'vi')")
        tab("ai")
        p.select_option("#provider", "auto")
        done()
        p.fill("#input", "")
        tab("ai")
        expect(p.locator("#left")).to_have_text("27/30")
        expect(p.locator("#provider option")).to_have_count(4)
        p.select_option("#provider", "gemini")
        pick("answer", "en")
        pick("length", "detailed")
        done()
        b = ask("một")
        assert b["prefer"] == "gemini" and b["style"] == {"lang": "en", "length": "detailed"} and "own" not in b
        # the picker next to the message box: the same choice as the AI tab, both ways
        expect(p.locator("#modelPick")).to_be_visible()
        expect(p.locator("#modelPick")).to_have_value("gemini")
        expect(p.locator("#modelPick option")).to_have_count(4)
        p.select_option("#modelPick", "openrouter")
        assert ask("hai")["prefer"] == "openrouter"
        tab("ai")
        expect(p.locator("#provider")).to_have_value("openrouter")
        done()
        p.select_option("#modelPick", "own")  # no key on this tab any more: the AI tab opens to set it up
        expect(p.locator("#panel-ai")).to_be_visible()
        expect(p.locator("#ownBox")).to_be_visible()
        done()
        tab("ai")
        p.select_option("#provider", "own")
        p.select_option("#ownPreset", "groq")
        p.fill("#ownKey", KEY)
        p.click("#ownTest")
        expect(p.locator("#ownSay")).to_contain_text("từ chối API key")
        models[0] = {"json": {"name": "Groq", "models": ["llama-x", "gpt-y"]}}
        p.click("#ownTest")
        expect(p.locator("#ownSay")).to_contain_text("Hãy chọn model")
        p.fill("#ownModel", "gpt-y")
        p.click("#ownTest")
        expect(p.locator("#ownSay")).to_contain_text("model gpt-y sẵn sàng")
        p.screenshot(path=SHOTS / "16-ai.png")
        done()
        b = ask("hai")
        assert b["own"] == {"preset": "groq", "model": "gpt-y", "key": KEY} and "prefer" not in b
        assert KEY not in p.evaluate("() => JSON.stringify(localStorage)"), "not remembered unless asked"
        assert KEY not in p.locator("#payloadView").text_content() and not any(KEY in o for o in others), "the key only goes with chat requests"
        p.reload()
        tab("ai")
        expect(p.locator("#ownKey")).to_have_value(KEY)
        p.check("#ownRemember")
        assert KEY in p.evaluate("() => JSON.stringify(localStorage)")
        p.uncheck("#ownRemember")
        assert KEY not in p.evaluate("() => JSON.stringify(localStorage)")
        p.select_option("#ownPreset", "custom")
        expect(p.locator("#ownUrl")).to_be_visible()
        expect(p.locator("#ownKey")).to_have_value("")  # a key is never carried over to another provider
        p.fill("#ownUrl", "https://api.example.com/v1")
        p.fill("#ownKey", KEY)
        p.fill("#ownModel", "m")
        done()
        assert ask("ba")["own"]["baseUrl"] == "https://api.example.com/v1"

        # words always masked: in messages and documents, whatever the detectors think
        tab("privacy")
        p.fill("#words", "Dự án Sao Mai\nthỏa thuận\n x \n")
        expect(p.locator("#wordsSay")).to_contain_text("2 từ")
        p.screenshot(path=SHOTS / "16-privacy.png")
        done()
        body = json.dumps(ask("Tiến độ DỰ ÁN SAO MAI thế nào?"), ensure_ascii=False)
        assert "sao mai" not in body.lower() and "[Sensitive_1]" in body, body
        p.set_input_files("#fileInput", FX / "hop_dong_tin_dung.pdf")
        expect(p.locator("#reviewDlg")).to_be_visible(timeout=30_000)
        expect(p.locator('mark.ent[data-src~="ner"]').first).to_be_visible(timeout=120_000)
        expect(p.locator("mark.ent.lb-Sensitive").first).to_be_visible()
        expect(p.locator("#previewView")).to_contain_text("[Sensitive_")
        expect(p.locator("#previewView")).not_to_contain_text("thỏa thuận")
        p.click("#confirmReview")

        # only after a deep scan: this Chrome has no GPU, so nothing leaves and nothing is lost
        tab("privacy")
        pick("deepOnly", "on")
        done()
        n = len(sent)
        p.fill("#input", "gửi thử")
        p.keyboard.press("Enter")
        expect(p.locator(".msg.ai").last).to_contain_text("chỉ cho gửi khi đã quét sâu", timeout=30_000)
        expect(p.locator("#input")).to_have_value("gửi thử")
        expect(p.locator("#attachChip")).to_contain_text("đã ẩn")
        assert len(sent) == n
        tab("privacy")
        pick("deepOnly", "off")

        # history only until the tab closes
        pick("history", "session")
        done()
        left = p.evaluate("() => Object.keys(localStorage).filter((k) => k.startsWith('veilguard.convs'))")
        assert left == [], left
        p.reload()
        expect(p.locator("#convList")).to_contain_text("xin chào")  # same tab: still there
        tab("privacy")
        pick("history", "keep")
        done()
        assert "xin chào" in p.evaluate("() => localStorage.getItem('veilguard.convs.alice')")

        # self-check, and the whole dialog in both languages and in the dark
        tab("check")
        n = len(sent)
        p.click("#runChecks")
        expect(p.locator("#copyChecks")).to_be_visible(timeout=60_000)
        assert len(sent) == n, "the check must not call the AI"
        expect(p.locator("#checks li")).to_have_count(10)
        expect(p.locator("#checks")).to_contain_text("Che đúng cả 4 giá trị mẫu")
        expect(p.locator("#checks")).to_contain_text("còn 27/30 lượt trong giờ")
        assert p.locator("#checks li.bad").count() == 0, p.locator("#checks li.bad").all_inner_texts()
        p.screenshot(path=SHOTS / "16-check.png")
        for name in ("general", "ai", "privacy", "check"):
            tab(name)
            p.wait_for_timeout(200)
            pick("lang", "vi") if name == "general" else None
            vi = p.evaluate(TEXTS)
            p.evaluate("() => VG.set('lang', 'en')")
            p.wait_for_timeout(200)
            assert not p.evaluate(LEFT), (name, p.evaluate(LEFT))
            p.evaluate("() => VG.set('theme', 'dark')")
            assert not p.evaluate(CONTRAST), (name, p.evaluate(CONTRAST))
            p.screenshot(path=SHOTS / f"16-{name}-en-dark.png")
            p.evaluate("() => { VG.set('theme', 'light'); VG.set('lang', 'vi'); }")
            p.wait_for_timeout(200)
            assert p.evaluate(TEXTS) == vi, (name, set(vi) ^ set(p.evaluate(TEXTS)))
        # keyboard: arrows move between tabs
        p.focus("#tab-check")
        p.keyboard.press("ArrowRight")
        expect(p.locator("#panel-general")).to_be_visible()
        # a phone: every tab fits, nothing is out of reach
        p.set_viewport_size({"width": 360, "height": 640})
        for name in ("general", "ai", "privacy", "check"):
            p.click(f"#tab-{name}")
            assert p.evaluate("() => { const d = document.querySelector('#settingsDlg').getBoundingClientRect(); return d.left >= 0 && d.right <= innerWidth && d.bottom <= innerHeight; }"), name
            expect(p.locator("#settingsDlg .set-foot .done-btn")).to_be_in_viewport()
            p.screenshot(path=SHOTS / f"16-phone-{name}.png")
        done()
        p.set_viewport_size({"width": 1440, "height": 900})

        # another account on this machine: no key, no words, no conversations of the first
        p.click("#logoutBtn")
        p.wait_for_url(URL)
        assert KEY not in p.evaluate("() => JSON.stringify(sessionStorage) + JSON.stringify(localStorage)")
        me["username"] = "bob"
        p.goto(URL + "chat")
        expect(p.locator("#account")).to_contain_text("bob")
        tab("privacy")
        expect(p.locator("#words")).to_have_value("")
        tab("ai")
        expect(p.locator("#ownKey")).to_have_value("")
        p.click("#resetPrefs")
        expect(p.locator("#provider")).to_have_value("auto")
        done()

        # the anonymize page has the tabs that make sense there
        p.goto(URL + "anonymize")
        p.wait_for_timeout(1500)
        p.locator("[data-settings]").first.click()
        assert p.locator("#settingsDlg [role=tab]").all_inner_texts() == ["Chung", "Riêng tư", "Kiểm tra"]
        p.click("#tab-check")
        p.click("#runChecks")
        expect(p.locator("#copyChecks")).to_be_visible(timeout=60_000)
        assert not errors, errors
    print("settings check passed")


if __name__ == "__main__":
    main()
