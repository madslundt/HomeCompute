#!/usr/bin/env python3
"""Exercise the built automation manager with synthetic, browser-local responses."""
import mimetypes
import os
from pathlib import Path
import unittest
from urllib.parse import urlsplit

DIST = Path(__file__).resolve().parents[1] / "deploy/ai-automation-manager/dist"
ITEM = {
    "id": "sample", "name": "Morning reading list", "task_description": "Gather new essays.",
    "project": "Reading room", "tag": "", "current_context": "", "success_criteria": "",
    "status": "Ready", "cadence": "time_slot", "time_to_run": "Morning", "days_to_run": ["Monday"],
    "update_style": "briefing", "notify_when": "every_run", "completion_rule": "manual_archive",
    "recipients": ["person.reader"], "recipient_names": ["Reader"], "last_run_at": None,
}
DELIVERED_RUN = {
    "id": "scheduled", "state": "delivered", "source": "scheduled",
    "scheduled_at": "2026-11-30T06:00:00Z", "started_at": "2026-11-30T06:00:01Z",
    "finished_at": "2026-11-30T06:00:13Z", "change_summary": "An essay was added to the reading list.",
}



def serve_fixture(route):
    url = urlsplit(route.request.url)
    if url.hostname != "manager.test":
        route.abort()
        return
    responses = {
        "/api/session": {"authenticated": True, "username": "Reader", "csrf_token": "fixture"},
        "/api/automations": {"automations": [ITEM]},
        "/api/recipients": {"recipients": [{"id": "person.reader", "name": "Reader"}]},
        "/api/automations/sample/runs": {"runs": [DELIVERED_RUN]},
    }
    if route.request.method != "GET":
        route.fulfill(status=405)
    elif url.path in responses:
        route.fulfill(json=responses[url.path])
    else:
        path = (DIST / (url.path.lstrip("/") or "index.html")).resolve()
        if path.is_relative_to(DIST) and path.is_file():
            route.fulfill(path=path, content_type=mimetypes.guess_type(path)[0])
        else:
            route.fulfill(status=404)


@unittest.skipUnless(os.environ.get("HOMECOMPUTE_REAL_PLAYWRIGHT") == "1", "requires Playwright and a frontend build")
class ResponsiveWorkspaceTest(unittest.TestCase):
    def test_library_selection_editor_and_back(self):
        from playwright.sync_api import expect, sync_playwright

        self.assertTrue((DIST / "index.html").is_file(), "Build deploy/ai-automation-manager first")
        with sync_playwright() as runtime, runtime.chromium.launch() as browser:
            for width in (320, 390, 1280):
                with self.subTest(width=width), browser.new_context(
                    viewport={"width": width, "height": 800}, is_mobile=width < 700, has_touch=width < 700
                ) as context:
                    page = context.new_page()
                    page.route("**/*", serve_fixture)
                    page.goto("http://manager.test/")
                    search = page.get_by_role("searchbox", name="Search automations")
                    search.fill("reading")
                    row = page.get_by_role("button", name="Morning reading list", exact=False)
                    expect(row).to_be_visible()
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                    row.click()
                    expect(page.get_by_text(DELIVERED_RUN["change_summary"])).to_be_visible()
                    queued = []

                    def run_requests(route):
                        if route.request.method == "POST":
                            self.assertEqual(route.request.headers["x-csrf-token"], "fixture")
                            queued.append(dict(DELIVERED_RUN, id="manual", source="manual", state="queued",
                                               started_at=None, finished_at=None, change_summary=None))
                            route.fulfill(json={"run": queued[0]})
                        else:
                            route.fulfill(json={"runs": queued + [DELIVERED_RUN]})

                    page.route("**/api/automations/sample/runs", run_requests)
                    actions = page.get_by_role("button", name="Automation actions")
                    actions.click()
                    page.get_by_role("button", name="Run now").click()
                    expect(page.get_by_text("Queued", exact=True)).to_be_visible()
                    actions.click()
                    expect(page.get_by_role("button", name="Run now")).to_be_disabled()
                    page.keyboard.press("Escape")
                    expect(actions).to_be_focused()
                    page.get_by_role("button", name="Edit details").click()
                    editor = page.get_by_role("dialog", name="Edit automation")
                    expect(editor).to_be_visible()
                    editor.get_by_role("radio", name="Hourly").check()
                    day = editor.get_by_role("button", name="Sunday")
                    day.click()
                    expect(day).to_have_attribute("aria-pressed", "true")
                    save = editor.get_by_role("button", name="Save automation")
                    expect(save).to_be_in_viewport()
                    self.assertLessEqual(editor.evaluate("el => el.scrollWidth"), width)
                    page.go_back()
                    expect(editor).to_be_hidden()
                    expect(page.get_by_role("heading", name=ITEM["name"])).to_be_visible()
                    if width < 700:
                        page.go_back()
                        expect(page.get_by_role("dialog")).to_have_count(0)
                        expect(row).to_be_focused()
                    expect(search).to_have_value("reading")


if __name__ == "__main__":
    unittest.main()
