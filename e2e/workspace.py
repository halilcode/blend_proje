import os
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("OUTCOMIA_URL", "http://127.0.0.1:8769")
VIEWPORTS = [(1920, 1080), (1440, 900), (1366, 768), (1024, 768), (768, 1024), (390, 844), (375, 812)]
THEMES = ["dark", "light", "obsidian", "aurora"]
ROLES = {
    "student": ("demo-student", "Competency profile", "morning", "dark"),
    "instructor": ("demo-instructor-1", "Course workspace", "afternoon", "light"),
    "head": ("demo-head", "Outcome analytics", "evening", "aurora"),
    "administrator": ("demo-admin", "System Administration", "night", "obsidian"),
}


def login(page, username):
    page.goto(f"{BASE}/accounts/login/")
    page.locator("#id_username").fill(username)
    page.locator("#id_password").fill(os.environ["OUTCOMIA_DEMO_PASSWORD"])
    page.locator(".login-submit").click()
    expect(page.locator("[data-workspace]")).to_be_visible()


def test_workspace_roles_themes_viewports_and_drawer():
    capture_dir = os.getenv("OUTCOMIA_WORKSPACE_CAPTURES")
    if capture_dir:
        Path(capture_dir).mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.getenv("OUTCOMIA_BROWSER_CHANNEL"))
        context = browser.new_context(locale="en-US", timezone_id="Europe/Istanbul", reduced_motion="reduce",
                                      viewport={"width": 1440, "height": 900})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        for role, (username, title, period, capture_theme) in ROLES.items():
            context.clear_cookies()
            page.set_viewport_size({"width": 1440, "height": 900})
            login(page, username)
            page.evaluate("(theme) => localStorage.setItem('outcomia-theme', theme)", capture_theme)
            page.goto(f"{BASE}/?workspace_time={period}")
            expect(page.locator("[data-workspace]")).to_have_attribute("data-period", period)
            expect(page.locator(".workspace-scope")).to_contain_text(title)
            assert page.locator("[data-workspace-name]").inner_text().strip()
            if capture_dir:
                page.screenshot(path=str(Path(capture_dir) / f"{role}.png"), animations="disabled")
            for theme in THEMES:
                page.evaluate("(theme) => document.documentElement.dataset.theme = theme", theme)
                for width, height in VIEWPORTS:
                    page.set_viewport_size({"width": width, "height": height})
                    assert page.evaluate("""() => {
                        const hero = document.querySelector('[data-workspace]');
                        const content = hero.querySelector('.workspace-content');
                        return hero.scrollWidth <= hero.clientWidth + 1 &&
                            content.getBoundingClientRect().right <= hero.getBoundingClientRect().right + 1;
                    }"""), (role, theme, width)
            if role == "student" and capture_dir:
                page.evaluate("() => document.documentElement.dataset.theme = 'light'")
                page.screenshot(path=str(Path(capture_dir) / "student-mobile.png"), animations="disabled")
            trigger = page.locator("[data-activity-open]")
            trigger.click()
            expect(page.locator("[data-workspace-drawer]")).to_be_visible()
            expect(page.locator("[data-activity-close]")).to_be_focused()
            if role == "student" and capture_dir:
                page.screenshot(path=str(Path(capture_dir) / "activity-mobile.png"), animations="disabled")
            page.keyboard.press("Escape")
            expect(trigger).to_be_focused()
        assert not errors, errors
        browser.close()


def test_local_timezones_and_live_period_transitions():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.getenv("OUTCOMIA_BROWSER_CHANNEL"))
        context = browser.new_context(locale="en-US", timezone_id="Europe/Istanbul", reduced_motion="reduce")
        page = context.new_page()
        page.clock.install(time=datetime(2026, 12, 27, 1, 59, 30, tzinfo=timezone.utc))
        login(page, "demo-student")
        greeting = page.locator("#workspace-greeting")
        expect(greeting).to_contain_text("Good night,")
        for milliseconds, phrase in [
            (31_000, "Good morning,"),
            (7 * 3_600_000, "Good afternoon,"),
            (5 * 3_600_000, "Good evening,"),
            (5 * 3_600_000, "Good night,"),
            (2 * 3_600_000, "Good night,"),
        ]:
            page.clock.fast_forward(milliseconds)
            expect(greeting).to_contain_text(phrase)
        expect(page.locator("[data-workspace-date]")).to_have_attribute("datetime", "2026-12-28")

        page.clock.set_system_time(datetime(2026, 12, 28, 8, tzinfo=timezone.utc))
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        expect(greeting).to_contain_text("Good morning,")

        west = browser.new_context(locale="en-US", timezone_id="America/Los_Angeles", reduced_motion="reduce")
        west_page = west.new_page()
        west_page.clock.install(time=datetime(2026, 12, 28, 8, tzinfo=timezone.utc))
        login(west_page, "demo-student")
        expect(west_page.locator("#workspace-greeting")).to_contain_text("Good night,")
        browser.close()

