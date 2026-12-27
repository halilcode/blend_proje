import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("OUTCOMIA_URL", "http://127.0.0.1:8769")


def sign_in(page, user):
    page.goto(f"{BASE}/accounts/login/")
    page.locator("#id_username").fill(user)
    page.locator("#id_password").fill(os.environ["OUTCOMIA_DEMO_PASSWORD"])
    page.locator(".login-submit").click()
    expect(page.locator("[data-workspace]")).to_be_visible()


def open_course(page):
    row = page.locator("#offering-table tbody tr").filter(has_text="CSE 311").first
    row.get_by_role("link", name="Open section").click()
    page.get_by_role("link", name="Participants", exact=True).click()
    expect(page.get_by_role("heading", name="Course participants")).to_be_visible()


def capture(page, filename):
    out = os.getenv("OUTCOMIA_PARTICIPANT_CAPTURES")
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(out) / filename), animations="disabled")


def test_directory_drawer_reports_and_mobile():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.getenv("OUTCOMIA_BROWSER_CHANNEL"))
        context = browser.new_context(locale="en-US", viewport={"width":1440,"height":900}, reduced_motion="reduce")
        page = context.new_page()
        failures = []
        page.on("pageerror", lambda error: failures.append(str(error)))
        sign_in(page, "demo-instructor-1")
        open_course(page)
        expect(page.locator(".participant-group").first).to_have_text("Instructors")
        expect(page.locator(".participant-summary")).to_contain_text("students")
        directory = page.url
        capture(page, "participants-desktop.png")
        page.set_viewport_size({"width":390,"height":844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        capture(page, "participants-mobile.png")
        trigger = page.locator("[data-participant-open]").first
        trigger.click()
        drawer = page.locator("[data-participant-drawer]")
        expect(drawer).to_be_visible()
        expect(drawer.get_by_text("Shared course")).to_be_visible()
        expect(drawer.get_by_text("Last course activity")).to_be_visible()
        expect(drawer.get_by_role("button", name="Close")).to_be_focused()
        capture(page, "participant-profile-mobile.png")
        page.keyboard.press("Escape")
        expect(trigger).to_be_focused()
        page.get_by_role("link", name="Course Engagement", exact=True).click()
        expect(page.get_by_role("heading", name="Daily unique active students")).to_be_visible()
        page.set_viewport_size({"width":1440,"height":900})
        page.evaluate("document.documentElement.dataset.theme='light'")
        capture(page, "course-engagement.png")

        context.clear_cookies()
        sign_in(page, "demo-student")
        page.goto(directory)
        expect(page.get_by_role("heading", name="Course participants")).to_be_visible()
        expect(page.get_by_label("Presence", exact=True)).to_have_count(0)
        expect(page.get_by_role("link", name="Course Engagement", exact=True)).to_have_count(0)
        page.locator("[data-participant-open]").first.click()
        expect(drawer.get_by_text("Shared course")).to_be_visible()
        expect(drawer.get_by_text("Last course activity")).to_have_count(0)
        page.keyboard.press("Escape")

        context.clear_cookies()
        sign_in(page, "demo-head")
        page.get_by_role("link", name="Course engagement", exact=True).click()
        expect(page.get_by_role("heading", name="Course engagement")).to_be_visible()
        context.clear_cookies()
        sign_in(page, "demo-admin")
        page.get_by_role("link", name="Activity settings", exact=True).click()
        expect(page.get_by_label("Activity retention in days")).to_be_visible()
        assert not failures, failures
        browser.close()


def test_hidden_idle_and_second_tab_do_not_send_repeated_interactions():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.getenv("OUTCOMIA_BROWSER_CHANNEL"))
        context = browser.new_context(locale="en-US")
        context.add_init_script("""window.testVisibility = 'hidden';
            Object.defineProperty(document, 'visibilityState', {get: () => window.testVisibility});""")
        page = context.new_page()
        signals = []

        def handle(route):
            signals.append(route.request.post_data or "")
            route.fulfill(status=204)

        context.route("**/activity/heartbeat/", handle)
        page.clock.install()
        sign_in(page, "demo-student")
        page.clock.fast_forward(11 * 60_000)
        assert not signals
        show = "() => { window.testVisibility = 'visible'; document.dispatchEvent(new Event('visibilitychange')); }"
        with page.expect_response("**/activity/heartbeat/"):
            page.evaluate(show)
        assert len(signals) == 1 and "navigate" in signals[0]
        page.clock.fast_forward(11 * 60_000)
        assert len(signals) == 1
        with page.expect_response("**/activity/heartbeat/"):
            page.locator("#workspace-greeting").click()
        assert len(signals) == 2 and "interact" in signals[1]

        page.evaluate("() => { window.testVisibility = 'hidden'; document.dispatchEvent(new Event('visibilitychange')); }")
        page.clock.fast_forward(60_000)
        page.locator("#workspace-greeting").click()
        assert len(signals) == 2
        second = context.new_page()
        second.goto(BASE + "/")
        expect(second.locator("[data-workspace]")).to_be_visible()
        assert len(signals) == 2
        with second.expect_response("**/activity/heartbeat/"):
            second.evaluate(show)
        assert len(signals) == 3 and "navigate" in signals[2]
        browser.close()

