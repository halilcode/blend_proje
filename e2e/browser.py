import os
import time
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("OUTCOMIA_URL", "http://127.0.0.1:8000")


@pytest.fixture(scope="module")
def chromium():
    for attempt in range(30):
        try:
            with urlopen(BASE, timeout=2):
                break
        except URLError:
            if attempt == 29:
                raise
            time.sleep(1)
    with sync_playwright() as playwright:
        channel = os.environ.get("OUTCOMIA_BROWSER_CHANNEL")
        browser = playwright.chromium.launch(channel=channel)
        yield browser
        browser.close()


def sign_in(page, username):
    page.goto(f"{BASE}/accounts/login/")
    page.locator("#id_username").fill(username)
    page.locator("#id_password").fill(os.environ["OUTCOMIA_DEMO_PASSWORD"])
    page.get_by_role("button", name="Sign in").click()


def test_student_desktop_and_mobile(chromium):
    page = chromium.new_page(locale="en-US")
    sign_in(page, "demo-student")
    expect(page.locator(".workspace-scope")).to_contain_text("Competency profile")
    page.get_by_label("Academic term").select_option(label="Fall 2026")
    page.get_by_role("button", name="Apply", exact=True).click()
    page.get_by_role("link", name="PO 1 Engineering knowledge").click()
    expect(page.get_by_text("85.0", exact=True).first).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("button", name="Menu").click()
    expect(page.get_by_role("navigation")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("navigation")).not_to_be_visible()
    page.close()


@pytest.mark.parametrize("username, heading", [
    ("demo-instructor-1", "Course workspace"), ("demo-head", "Outcome analytics"), ("demo-admin", "System Administration"),
])
def test_staff_logins(chromium, username, heading):
    page = chromium.new_page(locale="en-US")
    sign_in(page, username)
    expect(page.locator(".workspace-scope")).to_contain_text(heading)
    if username == "demo-instructor-1":
        page.get_by_role("link", name="Open section 01").first.click()
        page.get_by_role("link", name="Edit grades").first.click()
        expect(page.get_by_role("button", name="Save grades")).to_be_visible()
    elif username == "demo-head":
        page.locator("#navigation").get_by_role("link", name="Grade Viewer", exact=True).click()
        expect(page.get_by_role("heading", name="Grade Viewer")).to_be_visible()
    else:
        page.get_by_role("link", name="Administration").click()
        expect(page.get_by_role("heading", name="Site administration")).to_be_visible()
    page.close()



