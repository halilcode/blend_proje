import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

base = os.environ.get("OUTCOMIA_URL", "http://127.0.0.1:8000")
channel = os.environ.get("OUTCOMIA_BROWSER_CHANNEL")
target = Path(os.environ.get("OUTCOMIA_CAPTURE", "test-results/observatory"))
target.mkdir(parents=True, exist_ok=True)
errors = []

def login(page, username="demo-student"):
    page.goto(base+"/accounts/login/")
    page.locator("#id_username").fill(username)
    page.locator("#id_password").fill(os.environ["OUTCOMIA_DEMO_PASSWORD"])
    page.get_by_role("button",name="Sign in").click()
    page.wait_for_url(base+"/")

with sync_playwright() as p:
    browser=p.chromium.launch(channel=channel,args=["--enable-webgl","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    page=browser.new_page(locale="en-US", viewport={"width":1440,"height":900},reduced_motion="reduce")
    page.on("pageerror",lambda error: errors.append(str(error)))
    page.on("console",lambda note: errors.append(note.text) if note.type=="error" else None)
    login(page)
    page.get_by_role("link",name="Observatory",exact=True).click()
    expect(page.locator(".obs-canvas")).to_be_visible(timeout=20000)
    expect(page.locator("#obs-radar svg")).to_be_visible()
    expect(page.locator("#obs-period")).to_have_text("Fall 2026")
    page.locator("#obs-nodes button").first.click()
    expect(page.locator("#obs-evidence")).to_contain_text("CSE 311")
    expect(page.locator(".obs-score")).to_have_text("85.0")
    page.locator("#obs-reset-view").click()
    viewport=page.locator(".obs-canvas")
    bounds=viewport.bounding_box()
    page.mouse.move(bounds["x"]+bounds["width"]*.53,bounds["y"]+bounds["height"]*.57)
    page.mouse.down()
    page.mouse.move(bounds["x"]+bounds["width"]*.67,bounds["y"]+bounds["height"]*.62,steps=6)
    page.mouse.up()
    page.get_by_label("Compare with previous semester").check()
    expect(page.locator("#obs-delta-head")).to_be_visible()
    page.get_by_role("button",name="Previous semester").click()
    expect(page.locator("#obs-period")).to_have_text("Spring 2026")
    page.get_by_role("button",name="Current semester").click()
    expect(page.locator("#obs-period")).to_have_text("Fall 2026")
    page.get_by_role("button",name="Play journey").click()
    expect(page.locator("#obs-period")).to_have_text("Spring 2026")
    page.get_by_role("button",name="Pause").click()
    page.get_by_role("button",name="Current semester").click()
    page.get_by_role("button",name="Academic DNA",exact=True).click()
    expect(page.get_by_role("button",name="Academic DNA",exact=True)).to_have_attribute("aria-pressed","true")
    with page.expect_download() as png:
        page.get_by_role("button",name="Export PNG").click()
    assert png.value.suggested_filename=="outcomia-dna.png"
    page.screenshot(path=target/"dna-1440.png")
    page.get_by_role("button",name="Academic Wrapped").click()
    expect(page.get_by_role("dialog",name="Your semester in motion")).to_be_visible()
    page.keyboard.press("ArrowRight")
    expect(page.get_by_role("dialog",name="Courses completed")).to_be_visible()
    page.get_by_role("button",name="Skip to overview").click()
    with page.expect_download() as summary:
        page.get_by_role("button",name="Export summary").click()
    assert summary.value.suggested_filename=="outcomia-semester.png"
    page.screenshot(path=target/"wrapped-1440.png")
    page.get_by_role("button",name="Exit").click()
    page.get_by_role("button",name="Profile card",exact=True).click()
    page.get_by_role("button",name="Flip card").click()
    expect(page.locator("#card-back")).to_be_visible()
    page.get_by_role("button",name="Close",exact=True).click()
    for theme in ["Aurora","Obsidian","Porcelain","Midnight"]:
        page.keyboard.press("Control+k")
        page.get_by_role("combobox",name="Search commands or courses").fill(theme)
        page.keyboard.press("Enter")
        theme_id={"Aurora":"aurora","Obsidian":"obsidian","Porcelain":"light","Midnight":"dark"}[theme]
        expect(page.locator("html")).to_have_attribute("data-theme",theme_id)
    page.keyboard.press("Control+k")
    page.get_by_role("combobox",name="Search commands or courses").fill("CSE 311")
    expect(page.get_by_role("option").first).to_contain_text("CSE 311")
    page.keyboard.press("Escape")
    page.get_by_role("button",name="Academic Globe",exact=True).click()
    for width,height in [(1920,1080),(1440,900),(1366,768),(390,844)]:
        page.set_viewport_size({"width":width,"height":height})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), width
        page.screenshot(path=target/f"globe-{width}.png")
    assert not errors,errors
    staff=browser.new_page(locale="en-US")
    login(staff,"demo-instructor-1")
    assert staff.goto(base+"/observatory/").status==404
    staff.goto(base+"/")
    staff.keyboard.press("Control+k")
    staff.get_by_role("combobox").fill("Academic DNA")
    expect(staff.locator("#command-status")).to_have_text("No matching actions")
    browser.close()

    fallback_browser=p.chromium.launch(channel=channel,args=["--disable-webgl"])
    page=fallback_browser.new_page(locale="en-US")
    login(page)
    page.goto(base+"/observatory/")
    expect(page.locator("#obs-status")).to_contain_text("2D view")
    page.locator("#obs-nodes button").first.click()
    expect(page.locator(".obs-score")).to_have_text("85.0")
    fallback_browser.close()

print("WebGL, two-dimensional fallback, timeline, recap, card, exports, scoped commands and four viewports verified.")

