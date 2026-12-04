"""Login UI regression check, with mocked auth responses and real Pages CSP.

Run: .venv/bin/python backend/scripts/veily_check.py [URL] (make web-serve).
No credentials or AI requests leave this browser.
"""
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/").rstrip("/") + "/"
SHOTS = Path(__file__).resolve().parents[2] / "logs" / "ui"


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, color_scheme="light")
        ctx.add_init_script("""localStorage.setItem('veilguard.prefs', JSON.stringify({lang:'vi'}));
          Math.random = () => 0;
          document.addEventListener('DOMContentLoaded', () => window.originalVeily = document.querySelector('#veily svg'));
          new MutationObserver(() => {
            const v = document.getElementById('veily');
            if (v) sessionStorage.setItem('veily.lastState', v.dataset.state);
          }).observe(document, {subtree:true, attributes:true, attributeFilter:['data-state']});""")
        page, errors, pending, requests = ctx.new_page(), [], [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if "Content Security Policy" in m.text else None)
        ctx.route("**/api/me", lambda r: r.fulfill(json={"username": None}))

        def hold_login(route):
            requests.append(route.request.post_data_json | {"to": route.request.url.rsplit("/", 1)[-1]})
            pending.append(route)

        ctx.route("**/api/login", hold_login)
        ctx.route("**/api/register", hold_login)
        page.clock.install()
        page.goto(URL + "login")
        mascot = page.locator("#veily")

        def state(value):
            expect(mascot).to_have_attribute("data-state", value)
            assert page.evaluate("originalVeily === document.querySelector('#veily svg')")

        def submit():
            page.click("#loginBtn")
            expect(page.locator("#loginBtn")).to_be_disabled()
            expect(page.locator("#loginForm")).to_have_attribute("aria-busy", "true")
            page.wait_for_function("document.querySelector('#loginStatus').textContent.length > 0")
            assert pending

        def respond(status, data):
            pending.pop(0).fulfill(status=status, json=data)
            expect(page.locator("#loginBtn")).to_be_enabled()

        expect(page.locator("html")).to_have_attribute("lang", "en")
        state("IDLE")
        # Sample the real CSS timeline: readable lift, matching shadow and a seamless loop.
        motion = page.evaluate("""() => {
          const body = document.querySelector('.veily-float'), shadow = document.getElementById('veily-shadow');
          const a = body.getAnimations()[0], b = shadow.getAnimations()[0];
          a.pause(); b.pause();
          const samples = [0, .25, .5, .75, .9999, 1].map(phase => {
            a.currentTime = b.currentTime = phase * a.effect.getTiming().duration;
            return {y: new DOMMatrix(getComputedStyle(body).transform).f,
              shadow: new DOMMatrix(getComputedStyle(shadow).transform).a,
              opacity: Number(getComputedStyle(shadow).opacity)};
          });
          a.currentTime = b.currentTime = 0;
          a.play(); b.play();
          return samples;
        }""")
        assert motion[0]["y"] - motion[2]["y"] >= 5
        assert motion[2]["y"] < motion[1]["y"] < motion[0]["y"]
        assert motion[2]["shadow"] < motion[0]["shadow"] and motion[2]["opacity"] < motion[0]["opacity"]
        assert abs(motion[-2]["y"] - motion[0]["y"]) < .01
        assert motion[-1] == motion[0]
        page.clock.run_for(2800)
        expect(mascot).to_have_attribute("data-blink", "")
        page.clock.run_for(140)
        expect(mascot).not_to_have_attribute("data-blink", "")
        page.clock.resume()
        page.locator("#username").focus()
        page.keyboard.type("example")
        state("USERNAME_FOCUS")
        gaze = mascot.evaluate("e => e.style.getPropertyValue('--gaze-x')")
        page.keyboard.press("Home")
        assert gaze != mascot.evaluate("e => e.style.getPropertyValue('--gaze-x')")
        page.locator("#password").fill("test-password")
        state("PASSWORD_FOCUS")
        page.locator("#passwordToggle").focus()
        page.keyboard.press("Space")
        state("PASSWORD_VISIBLE")
        expect(page.locator("#passwordToggle")).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#password")).to_have_attribute("type", "text")
        assert page.locator(".veily-eyes").evaluate("e => getComputedStyle(e).visibility") == "hidden"
        page.wait_for_timeout(450)
        # Check both full eye ellipses fit inside their transformed hand ellipses.
        assert page.evaluate("""() => ['left', 'right'].every(side => {
          const eye = document.querySelector(`#veily-${side}-eye ellipse`);
          const hand = document.getElementById(`veily-${side}-hand`);
          const [x,y,rx,ry] = ['cx','cy','rx','ry'].map(a => eye[a].baseVal.value);
          return Array.from({length:32}, (_,i) => {
            const a = i * Math.PI / 16;
            const p = new DOMPoint(x + rx*Math.cos(a), y + ry*Math.sin(a))
              .matrixTransform(eye.getScreenCTM()).matrixTransform(hand.getScreenCTM().inverse());
            return ((p.x-hand.cx.baseVal.value)/hand.rx.baseVal.value)**2
              + ((p.y-hand.cy.baseVal.value)/hand.ry.baseVal.value)**2 <= 1;
          }).every(Boolean);
        })""")
        page.locator("#username").focus()
        state("PASSWORD_VISIBLE")
        page.wait_for_timeout(200)
        state("PASSWORD_VISIBLE")
        page.screenshot(path=SHOTS / "veily-login-covered.png")
        page.click("#passwordToggle")
        state("IDLE")
        page.locator("#password").focus()
        state("PASSWORD_FOCUS")
        # Programmatic activation preserves field focus, so hiding returns to PASSWORD_FOCUS.
        page.locator("#passwordToggle").evaluate("b => b.click()")
        state("PASSWORD_VISIBLE")
        page.locator("#passwordToggle").evaluate("b => b.click()")
        state("PASSWORD_FOCUS")
        page.locator("#username").fill("example")
        submit()
        state("LOADING")
        page.locator("#loginForm").evaluate("f => f.requestSubmit()")
        assert len(requests) == 1, "duplicate submit while loading"
        assert requests[-1] == {"username": "example", "password": "test-password", "to": "login"}
        respond(401, {"error": "bad_login"})
        state("ERROR")
        expect(page.locator("#loginError")).to_have_text("Wrong username or password.")
        expect(page.locator("#password")).to_have_attribute("aria-invalid", "true")
        page.locator("#password").fill("retry")
        state("PASSWORD_FOCUS")
        expect(page.locator("#loginError")).to_be_hidden()
        submit()
        state("LOADING")
        page.click("#passwordToggle")
        state("PASSWORD_VISIBLE")
        respond(429, {"error": "too_many_logins"})
        state("PASSWORD_VISIBLE")
        expect(page.locator("#loginError")).to_contain_text("Too many attempts")
        page.click("#passwordToggle")
        state("ERROR")
        page.locator("#password").fill("retry")
        submit()
        pending.pop(0).abort()
        expect(page.locator("#loginError")).to_contain_text("Cannot reach the server")
        state("ERROR")
        page.locator("#password").fill("retry")
        submit()
        pending.pop(0).fulfill(status=502, content_type="text/plain", body="Bad gateway")
        expect(page.locator("#loginError")).to_contain_text("please try again later")
        state("ERROR")

        # Sign-up entry: anyone may make an account; the browser checks the rules before anything is sent.
        page.goto(URL + "login#register")
        page.reload()  # Exercise a fresh entry; adding only a hash keeps the existing document.
        expect(page.locator("#loginTitle")).to_have_text("Create your account")
        expect(page.locator("#loginBtnText")).to_have_text("Create account")
        expect(page.locator("#usernameHint")).to_be_visible()
        expect(page.locator("#password")).to_have_attribute("autocomplete", "new-password")
        count = len(requests)
        page.click("#loginBtn")
        for name, pw in (("a b", "matkhau-dai"), ("new.user", "short")):
            page.locator("#username").fill(name)
            page.locator("#password").fill(pw)
            page.click("#loginBtn")
        assert len(requests) == count  # required, pattern and minlength stopped all three
        page.locator("#username").fill("New.User")
        page.locator("#password").fill("matkhau-dai")
        expect(page.locator("#confirm")).to_be_visible()
        page.locator("#confirm").fill("matkhau-khac")
        state("PASSWORD_FOCUS")  # the second password is just as private
        page.click("#loginBtn")
        assert len(requests) == count  # the two passwords differ
        assert page.locator("#confirm").evaluate("e => e.validationMessage") == "The passwords do not match."
        page.locator("#passwordToggle").click()
        expect(page.locator("#confirm")).to_have_attribute("type", "text")
        state("PASSWORD_VISIBLE")
        page.locator("#passwordToggle").click()
        expect(page.locator("#confirm")).to_have_attribute("type", "password")
        page.locator("#confirm").fill("matkhau-dai")
        submit()
        assert requests[-1] == {"username": "New.User", "password": "matkhau-dai", "to": "register"}
        expect(page.locator("#loginBtnText")).to_have_text("Creating account…")
        respond(409, {"error": "username_taken"})
        expect(page.locator("#loginError")).to_contain_text("username is taken")
        expect(page.locator("#username")).to_have_attribute("aria-invalid", "true")
        expect(page.locator("#password")).not_to_have_attribute("aria-invalid", "true")
        state("ERROR")
        page.screenshot(path=SHOTS / "veily-signup.png")
        page.click("#registerBtn")  # back to logging in: words, rules and the address follow
        expect(page.locator("#loginTitle")).to_have_text("Welcome back")
        expect(page.locator("#usernameHint")).to_be_hidden()
        expect(page.locator("#confirmBox")).to_be_hidden()
        expect(page.locator("#loginError")).to_be_hidden()
        assert page.locator("#username").get_attribute("pattern") is None and not page.url.endswith("#register")
        page.locator("#username").fill("")
        page.locator("#password").fill("")
        count = len(requests)
        page.click("#loginBtn")
        assert len(requests) == count
        for width in (320, 390, 768, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
            page.locator("#username").fill("example")
            page.locator("#password").fill("wrong")
            before = page.locator(".login-card").bounding_box()
            submit()
            respond(503, {"error": "network"})
            assert page.locator(".login-card").bounding_box() == before, (width, "feedback shifted the layout")
            page.locator("#password").fill("")
            page.locator("#username").fill("")
            page.locator("#username").blur()
            page.wait_for_timeout(450)
            page.screenshot(path=SHOTS / f"veily-login-{width}.png", full_page=True)
        for theme in ("light", "dark"):
            page.emulate_media(color_scheme=theme, reduced_motion="reduce")
            page.locator("#passwordToggle").click()
            state("PASSWORD_VISIBLE")
            assert page.locator(".veily-float").evaluate("e => getComputedStyle(e).animationName") == "none"
            assert page.locator(".veily-arm-left").evaluate("e => getComputedStyle(e).transitionDuration") == "0s"
            page.screenshot(path=SHOTS / f"veily-login-{theme}-reduced.png")
            page.locator("#passwordToggle").click()
        page.emulate_media(reduced_motion="no-preference")
        page.evaluate("VG.set('motion', 'off')")
        assert page.locator(".veily-float").evaluate("e => getComputedStyle(e).animationName") == "none"
        page.evaluate("VG.set('lang', 'vi')")
        expect(page.locator("html")).to_have_attribute("lang", "en")
        page.evaluate("VG.set('motion', 'system')")

        # Success still redirects immediately to HOME, ignoring any untrusted next parameter.
        page.goto(URL + "login?next=https://evil.example")
        page.locator("#username").fill("example")
        page.locator("#password").fill("correct")
        submit()
        assert requests[-1]["to"] == "login"
        ctx.unroute("**/api/me")
        ctx.route("**/api/me", lambda r: r.fulfill(json={"username": "example"}))
        pending.pop(0).fulfill(json={"username": "example"})
        page.wait_for_url(URL)
        assert page.evaluate("sessionStorage.getItem('veily.lastState')") == "SUCCESS"
        assert page.evaluate("localStorage.getItem('veilguard.user')") == "example"
        page.goto(URL + "login")
        page.wait_for_url(URL)
        assert not errors, errors
        browser.close()
    print("Veily check passed: seven states, privacy coverage, auth responses, keyboard, themes and responsive layouts")


if __name__ == "__main__":
    main()
