import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

password = os.environ["OUTCOMIA_ROLE_DEMO_PASSWORD"]
base = os.getenv("OUTCOMIA_URL", "http://127.0.0.1:8769")
output = Path(os.getenv("OUTCOMIA_CAPTURE", "test-results/rbac"))
output.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.getenv("OUTCOMIA_BROWSER_CHANNEL"))
    context = browser.new_context(locale="en-US", viewport={"width":1440,"height":900}, reduced_motion="reduce")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    names = {"elif":"Competency profile", "can":"Competency profile", "deniz":"Competency profile",
             "mert":"Competency profile", "hoca":"Course workspace", "hoca2":"Course workspace",
             "bolum_baskani":"Outcome analytics", "admin":"System Administration"}
    for user, heading in names.items():
        context.clear_cookies()
        page.set_viewport_size({"width":1440,"height":900})
        errors.clear()
        page.goto(base + "/accounts/login/")
        if user == "elif":
            page.get_by_text("Explore demo accounts", exact=True).click()
            page.get_by_role("button", name="elif", exact=True).click()
            expect(page.locator("#id_username")).to_have_value("elif")
        else:
            page.locator("#id_username").fill(user)
        page.get_by_label("Password").fill(password)
        page.get_by_role("button",name="Sign in").click()
        expect(page.locator(".workspace-scope")).to_contain_text(heading)
        role = {"elif":"student","hoca":"instructor","bolum_baskani":"head","admin":"admin"}.get(user)
        if role:
            page.screenshot(path=output/f"{role}-desktop.png", full_page=False)
            page.set_viewport_size({"width":390,"height":844})
            page.wait_for_timeout(100)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), role
            page.screenshot(path=output/f"{role}-mobile.png", full_page=False)
            page.set_viewport_size({"width":1440,"height":900})
        if user == "elif":
            page.locator("#navigation").get_by_role("link",name="My Grades",exact=True).click()
            expect(page.get_by_text("Read-only access")).to_be_visible()
            assert page.get_by_text("Draft",exact=True).count() == 0
        elif user == "hoca":
            page.get_by_role("link",name="Open section 01").first.click()
            page.get_by_role("link",name="Course Gradebook").click()
            expect(page.get_by_role("button",name="Save grade changes")).to_be_visible()
        elif user == "bolum_baskani":
            page.locator("#navigation").get_by_role("link",name="Grade Viewer",exact=True).click()
            expect(page.get_by_text("Read-only access")).to_be_visible()
            assert page.get_by_role("button",name="Save grades").count() == 0
            page.locator("#navigation").get_by_role("link",name="Contribution Matrix",exact=True).click()
            expect(page.get_by_role("heading",name="Contribution Matrix")).to_be_visible()
            with page.expect_download() as download:
                page.get_by_role("link",name="Export Excel").click()
            assert download.value.suggested_filename == "contribution-matrix.xlsx"
        elif user == "admin":
            page.get_by_role("link",name="User Management").first.click()
            expect(page.get_by_role("heading",name="User Management")).to_be_visible()
            page.get_by_role("link",name="Audit Logs").click()
            expect(page.get_by_role("heading",name="Audit Logs")).to_be_visible()
        assert not errors, errors
    browser.close()
print("Eight role logins; four desktop/mobile layouts; gradebook, grade viewers, matrix download and admin routes verified.")




