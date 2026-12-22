# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Tests for the Firefox add-on of the macro search app (issue #21).

The first class needs no browser. The second class installs the add-on as a
temporary add-on in headless Firefox over WebDriver BiDi, runs the shared
cases of test_cases/search.json, and tests "Remember the files". It needs
the websockets package:

  uv run --with websockets python -m unittest test_firefox_addon

Without websockets or Firefox, the second class is skipped.
"""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
import zipfile
from pathlib import Path

import build_firefox_addon as build
import macro_rules as rules

HERE = Path(__file__).parent
CASES = json.loads((HERE / "test_cases" / "search.json").read_text(encoding="utf-8"))
DRAFT_CASES = json.loads((HERE / "test_cases" / "draft.json").read_text(encoding="utf-8"))
SOURCE = (HERE / "macro_search.html").read_text(encoding="utf-8")
FIREFOX = Path(os.environ.get("FIREFOX", "/Applications/Firefox.app/Contents/MacOS/firefox"))
ADDON_ID = "zendesk-macro-search@thunderbird.net"


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "addon"
        cls.xpi = build.build(cls.out)
        cls.manifest = json.loads((cls.out / "manifest.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_no_host_permission(self):
        # activeTab gives access to a ticket tab only after the menu item or the shortcut (issue #22).
        # clipboardRead: "Fill in the copied macro draft" reads a draft of new_macro_app.py (issue #23).
        self.assertEqual(self.manifest["permissions"], ["storage", "menus", "activeTab", "scripting", "clipboardRead"])
        self.assertEqual(self.manifest["background"]["scripts"],
                         ["apply_macro.js", "fill_draft.js", "draft_text.js", "insert_text.js", "background.js"])
        # On macOS, Firefox reads Option+Shift+M as the typed character "Â", and
        # macOS itself can use Control+Shift+M.
        self.assertEqual(self.manifest["commands"]["find-macro"]["suggested_key"],
                         {"default": "Alt+Shift+M", "mac": "Command+Shift+M"})
        # Without default_area, Firefox hides the button in the Extensions menu.
        self.assertEqual(self.manifest["action"]["default_area"], "navbar")
        for key in ("host_permissions", "optional_permissions", "optional_host_permissions",
                    "content_scripts", "web_accessible_resources", "externally_connectable"):
            self.assertNotIn(key, self.manifest)
        self.assertEqual(self.manifest["browser_specific_settings"]["gecko"]["id"], ADDON_ID)
        self.assertEqual(self.manifest["browser_specific_settings"]["gecko"]["data_collection_permissions"],
                         {"required": ["none"]})

    def test_csp_allows_no_network_and_no_inline_script(self):
        for csp in (self.manifest["content_security_policy"]["extension_pages"],
                    re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"',
                              (self.out / "search.html").read_text()).group(1)):
            self.assertIn("default-src 'none'", csp)
            self.assertIn("script-src 'self'", csp)
            self.assertNotIn("unsafe-eval", csp)
            self.assertNotRegex(csp, r"script-src[^;]*unsafe-inline")
            self.assertNotRegex(csp, r"connect-src")

    def test_the_page_is_macro_search_html(self):
        page = (self.out / "search.html").read_text()
        self.assertEqual((self.out / "search.js").read_text(), build.SCRIPT.search(SOURCE).group(1))
        self.assertEqual(re.findall(r"<script[^>]*>", page),
                         ['<script src="macro_draft.js">', '<script src="host.js">', '<script src="search.js">'])
        self.assertNotIn("<script>", page)
        self.assertNotRegex(page, r"<[^>]+\son[a-z]+=")
        # Except for the scripts and the CSP, the page is macro_search.html.
        page = page.replace("<!-- Made by build_firefox_addon.py from macro_search.html. Do not edit. -->\n", "", 1)
        page = re.sub(r'<meta name="macro-search-build" content="[^"]*">', "", page, count=1)
        page = page.replace(build.PAGE_SCRIPTS, "SCRIPT")
        self.assertEqual(page.replace("script-src 'self'", "CSP"),
                         build.CSP_HASH.sub("CSP", build.SCRIPT.sub("SCRIPT", SOURCE)))

    def test_build_label(self):
        """Issue #30: search.html has the git commit of the build."""
        label = build.build_label()
        self.assertRegex(label, r"^[0-9a-f]{4,40}(\+changes)?$")
        page = (self.out / "search.html").read_text()
        self.assertIn(f'<meta charset="utf-8"><meta name="macro-search-build" content="{label}">', page)
        self.assertNotIn("macro-search-build", build.addon_files(SOURCE)["search.html"])
        with tempfile.TemporaryDirectory() as tmp:
            build.build(Path(tmp) / "addon", label="")
            self.assertNotIn("macro-search-build", (Path(tmp) / "addon" / "search.html").read_text())

    def test_only_host_js_uses_browser_storage(self):
        for name in ("search.js", "background.js", "apply_macro.js"):
            self.assertNotIn("browser.storage.local", (self.out / name).read_text())

    def test_background_never_submits_or_calls_the_api(self):
        for name in ("background.js", "apply_macro.js", "fill_draft.js", "draft_text.js", "insert_text.js"):
            text = (self.out / name).read_text()
            for word in ("fetch(", "XMLHttpRequest", "/api/v2", "submit", "macro-form-save-button"):
                self.assertNotIn(word, text.replace("submits the ticket", "").replace("until the agent submits", ""))
        self.assertIn("browser.storage.local", (self.out / "host.js").read_text())

    def test_apply_runs_in_the_page_world(self):
        # Zendesk did not react to the clicks of applyMacroInZendesk() in a
        # content script. The tests run it in the page world, as the add-on does.
        source = (self.out / "background.js").read_text()
        self.assertRegex(source, r'world: "MAIN", func: applyMacroInZendesk\b')

    def test_xpi_holds_the_files(self):
        with zipfile.ZipFile(self.xpi) as z:
            self.assertEqual(sorted(z.namelist()), sorted(p.name for p in self.out.iterdir()))
        for name in ("apply_macro.js", "fill_draft.js", "draft_text.js", "insert_text.js", "macro_draft.js",
                     "background.js", "host.js", "icon.svg"):
            self.assertTrue((self.out / name).is_file())

    def test_refuses_to_delete_another_folder(self):
        other = Path(self.tmp.name) / "other"
        other.mkdir()
        (other / "keep.txt").write_text("x")
        with self.assertRaises(ValueError):
            build.build(other)
        self.assertTrue((other / "keep.txt").is_file())


class Bidi:
    """A small WebDriver BiDi client for one headless Firefox."""

    def __init__(self, profile: Path, prefs: dict):
        from websockets.sync.client import connect
        (profile / "user.js").write_text("".join(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n"
                                                 for k, v in prefs.items()))
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        # System access lets BiDi run scripts in moz-extension pages. Only
        # this test Firefox, with its own temporary profile, gets it.
        self.proc = subprocess.Popen([str(FIREFOX), "--headless", "--no-remote", "--profile", str(profile),
                                      f"--remote-debugging-port={port}"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     env={**os.environ, "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1"})
        for _ in range(150):
            try:
                self.ws = connect(f"ws://127.0.0.1:{port}/session", max_size=None)
                break
            except OSError:
                time.sleep(0.2)
        else:
            self.close()
            raise RuntimeError("Firefox did not start the BiDi server")
        self.n = 0
        self.cmd("session.new", capabilities={})
        self.context = self.cmd("browsingContext.getTree")["contexts"][0]["context"]

    def cmd(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.n:
                if msg["type"] != "success":
                    raise RuntimeError(f"{method}: {msg.get('message')}")
                return msg["result"]

    def js(self, expression, context=None):
        """The value of a JavaScript expression. JSON.stringify keeps it simple."""
        res = self.cmd("script.evaluate", expression=f"Promise.resolve({expression}).then(JSON.stringify)",
                       target={"context": context or self.context}, awaitPromise=True)
        if res["type"] != "success":
            raise RuntimeError(res["exceptionDetails"]["text"])
        value = res["result"].get("value")
        return None if value is None else json.loads(value)

    def run(self, source):
        """Run a script as it is, for example to load a file into the page."""
        res = self.cmd("script.evaluate", expression=source, target={"context": self.context}, awaitPromise=False)
        if res["type"] != "success":
            raise RuntimeError(res["exceptionDetails"]["text"])

    def wait(self, expression, timeout=10):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.js(f"!!({expression})"):
                return
            time.sleep(0.05)
        raise AssertionError(f"timed out: {expression}")

    def set_files(self, selector, paths):
        """Choose files in a file input. BiDi input.setFiles does not work in add-on
        pages, so a DataTransfer gives the input its files, and the page gets the
        same change event as after a choice in the file picker."""
        files = {p.name: p.read_text(encoding="utf-8") for p in paths}
        self.js(f"""(() => {{
            const input = document.querySelector({json.dumps(selector)});
            const dt = new DataTransfer();
            for (const [name, text] of Object.entries({json.dumps(files)})) {{
                dt.items.add(new File([text], name, {{ type: "application/json" }}));
            }}
            input.files = dt.files;
            input.dispatchEvent(new Event("change", {{ bubbles: true }}));
        }})()""")

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass
        self.proc.terminate()
        self.proc.wait(timeout=10)


class AddonInFirefox(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import websockets.sync.client  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("websockets is not available")
        if not FIREFOX.is_file():
            raise unittest.SkipTest(f"Firefox is not at {FIREFOX}")
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        build.build(tmp / "addon")
        (tmp / "profile").mkdir()
        cls.uuid = str(uuid.uuid4())
        try:
            cls.ff = Bidi(tmp / "profile", {"extensions.webextensions.uuids": json.dumps({ADDON_ID: cls.uuid})})
            cls.ff.cmd("webExtension.install", extensionData={"type": "path", "path": str(tmp / "addon")})
        except Exception:
            cls.tmp.cleanup()
            raise
        cls.macros = tmp / "macros.json"
        cls.groups = tmp / "groups.json"
        cls.macros.write_text(json.dumps({"macros": CASES["macros"], "exported_at": CASES["exported_at"]}))
        cls.groups.write_text(json.dumps({"groups": CASES["groups"]}))

    @classmethod
    def tearDownClass(cls):
        cls.ff.close()
        shutil.rmtree(cls.tmp.name, ignore_errors=True)

    def open(self, ready):
        self.ff.cmd("browsingContext.navigate", context=self.ff.context,
                    url=f"moz-extension://{self.uuid}/search.html", wait="complete")
        self.ff.wait(f"document.querySelector({json.dumps(ready)})")

    def stored(self):
        return self.ff.js("browser.storage.local.get().then(s => Object.keys(s).sort())")

    def test_0_toolbar_button_opens_the_search(self):
        chrome = self.ff.cmd("browsingContext.getTree", **{"moz:scope": "chrome"})["contexts"][0]["context"]
        button = "document.getElementById('zendesk-macro-search_thunderbird_net-BAP')"
        end = time.monotonic() + 10
        while not self.ff.js(f"!!{button}", chrome) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(self.ff.js(f"{button}.closest('#nav-bar') !== null", chrome), True)
        self.ff.js(f"{button}.click()", chrome)
        url = f"moz-extension://{self.uuid}/search.html"
        tabs = "gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec)"
        end = time.monotonic() + 10
        while url not in self.ff.js(tabs, chrome) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertIn(url, self.ff.js(tabs, chrome))
        self.ff.js("gBrowser.removeTab(gBrowser.tabs.at(-1))", chrome)

    def test_0_shortcut_opens_the_search(self):
        # Outside a Zendesk ticket, the shortcut opens the search in a tab (issue #22).
        chrome = self.ff.cmd("browsingContext.getTree", **{"moz:scope": "chrome"})["contexts"][0]["context"]
        modifiers = "accel,shift" if sys.platform == "darwin" else "alt,shift"
        keys = (f"[...document.querySelectorAll('key[modifiers=\"{modifiers}\"]')]"
                ".filter(k => (k.getAttribute('key') || '').toUpperCase() === 'M')")
        self.assertEqual(self.ff.js(f"{keys}.length", chrome), 1)
        self.ff.js(f"{keys}[0].doCommand()", chrome)
        url = f"moz-extension://{self.uuid}/search.html"
        tabs = "gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec)"
        end = time.monotonic() + 10
        while url not in self.ff.js(tabs, chrome) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertIn(url, self.ff.js(tabs, chrome))
        self.ff.js("gBrowser.removeTab(gBrowser.tabs.at(-1))", chrome)

    def test_1_shared_cases(self):
        self.open("#files")
        self.ff.js("window.macroSearchTest.load(%s, %s)" % (
            json.dumps({"macros": CASES["macros"], "exported_at": CASES["exported_at"]}),
            json.dumps({"groups": CASES["groups"]})))
        got = self.ff.js("%s.map(c => window.macroSearchTest.search(c.q, c.filters, c.sort))"
                         % json.dumps(CASES["search"]))
        self.assertEqual(got, [c["results"] for c in CASES["search"]])
        # Issue #30: the search page shows the add-on version and the build.
        self.ff.js("location.hash = '#/?q=zebra'")
        self.ff.wait("document.getElementById('results')")
        version = json.loads((HERE / "firefox_addon" / "manifest.json").read_text())["version"]
        self.assertIn(f"Add-on {version}, build {build.build_label()}",
                      self.ff.js("document.getElementById('results').textContent"))

    def test_2_files_are_not_remembered_after_opt_out(self):
        self.open("#files")
        # Remember is on by default. The colleague clears the checkbox.
        self.assertTrue(self.ff.js("document.getElementById('remember').checked"))
        self.ff.js("document.getElementById('remember').click()")
        self.ff.set_files("#files", [self.macros, self.groups])
        self.ff.wait("document.querySelector('form#search')")
        self.assertEqual(self.stored(), [])
        self.assertFalse(self.ff.js("!!document.getElementById('forget')"))
        self.open("#files")

    def test_3_remember_and_forget(self):
        self.open("#files")
        self.ff.set_files("#files", [self.macros, self.groups])
        self.ff.wait("document.querySelector('form#search')")
        self.ff.wait("document.getElementById('forget')")
        self.assertEqual(self.stored(), ["groups", "macros"])

        # A new tab shows the remembered macros with the group names.
        self.open("form#search")
        n = len(CASES["macros"])
        self.assertEqual(self.ff.js("document.querySelector('.count').textContent"),
                         f"{n} of {n} macros · Macros exported 2026-11-27 18:00 UTC")
        self.assertIn("Donor Support", self.ff.js("document.querySelector('table.results').textContent"))
        self.ff.js("location.hash = '#/load'")
        self.ff.wait("document.getElementById('remember')")
        self.assertTrue(self.ff.js("document.getElementById('remember').checked"))

        self.ff.js("location.hash = '#/'")
        self.ff.wait("document.getElementById('forget')")
        self.ff.js("document.getElementById('forget').click()")
        self.ff.wait("!document.getElementById('forget')")
        self.assertEqual(self.stored(), [])
        self.open("#files")
        # The files are gone, and the next load is remembered again by default.
        self.assertTrue(self.ff.js("document.getElementById('remember').checked"))


    # --- "Find a macro" (issue #22) -------------------------------------------

    def apply(self, title, query=""):
        """Run apply_macro.js in the fake ticket page, and return its result and the page events."""
        page = (HERE / "test_cases" / "fake_zendesk_ticket.html").resolve().as_uri() + query
        self.ff.cmd("browsingContext.navigate", context=self.ff.context, url=page, wait="complete")
        script = (HERE / "firefox_addon" / "apply_macro.js").read_text()
        result = self.ff.js(f"(() => {{ {script}\n return applyMacroInZendesk({json.dumps(title)}); }})()")
        return result, self.ff.js("window.events")

    def test_4_apply_chooses_the_one_matching_entry(self):
        result, events = self.apply("Thundermail::Aliases - Delete alias")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(events, [["applied", "Thundermail::Aliases - Delete alias"]])
        # Spaces around "::" do not matter.
        result, events = self.apply("Donation :: Card ::Update")
        self.assertEqual((result, events), ({"ok": True}, [["applied", "Donation::Card::Update"]]))

    def test_5_apply_stops_without_one_match(self):
        result, events = self.apply("Thundermail::Aliases - Delete alias", "?dup=1")
        self.assertFalse(result["ok"])
        self.assertIn("2 macros with the title", result["message"])
        self.assertEqual(events, [["closed"]])
        result, events = self.apply("Thundermail::Renamed macro")
        self.assertEqual(result, {"ok": False, "missingTitle": True,
                                  "message": 'Zendesk shows no macro with the title "Thundermail::Renamed macro".'})
        self.assertEqual(events, [["closed"]])
        result, events = self.apply("Thundermail::Aliases - Delete alias", "?changed=1")
        self.assertIn("ticket page changed", result["message"])
        self.assertEqual(events, [["closed"]])

    def test_6_apply_buttons_only_in_the_find_a_macro_window(self):
        load = "window.macroSearchTest.load(%s, %s)" % (json.dumps({"macros": CASES["macros"]}),
                                                         json.dumps({"groups": CASES["groups"]}))
        self.open("#files")
        self.ff.js("browser.storage.local.clear()")
        self.ff.js(load)
        self.ff.js("location.hash = '#/?q=refund'")
        self.ff.wait("document.querySelector('table.results')")
        self.assertEqual(self.ff.js("document.querySelectorAll('button.apply').length"), 0)

        # A ticket tab that does not exist: Apply shows the error of background.js.
        self.ff.cmd("browsingContext.navigate", context=self.ff.context,
                    url=f"moz-extension://{self.uuid}/search.html?pick=987654", wait="complete")
        self.ff.wait("document.querySelector('#files')")
        self.ff.js(load)
        self.ff.js("location.hash = '#/?q=refund'")
        self.ff.wait("document.querySelector('button.apply')")
        self.assertIn("Zendesk saves nothing until you submit", self.ff.js("document.querySelector('.notice').textContent"))
        self.ff.js("document.querySelector('button.apply').click()")
        self.ff.wait("document.querySelector('p.error')")
        self.assertIn("The ticket tab is closed.", self.ff.js("document.querySelector('p.error').textContent"))

    def test_6_read_the_brand_of_the_ticket(self):
        # Issue #34: only the brand field of the open ticket counts.
        script = (HERE / "firefox_addon" / "apply_macro.js").read_text()
        for query, brand in [("", ""), ("?brand=Thundermail", "Thundermail"),
                             ("?brand=Thunderbird%20App%20Store%20Reviews", "Thunderbird App Store Reviews"),
                             ("?brand=Thundermail&twice=1", "")]:
            page = (HERE / "test_cases" / "fake_zendesk_ticket.html").resolve().as_uri() + query
            self.ff.cmd("browsingContext.navigate", context=self.ff.context, url=page, wait="complete")
            self.assertEqual(self.ff.js(f"(() => {{ {script}\n return readTicketBrand(); }})()"), brand)

    def pick_window(self, query, macros=None):
        """Open the Find a macro window with a query, load the macros, and return the address and the chips."""
        self.ff.cmd("browsingContext.navigate", context=self.ff.context, url="about:blank", wait="complete")
        self.ff.cmd("browsingContext.navigate", context=self.ff.context,
                    url=f"moz-extension://{self.uuid}/search.html?{query}", wait="complete")
        self.ff.wait("document.querySelector('#files')")
        self.ff.js("window.macroSearchTest.load(%s, %s)" % (json.dumps({"macros": macros or CASES["macros"]}),
                                                            json.dumps({"groups": CASES["groups"]})))
        self.ff.js("location.hash = '#/'")
        self.ff.wait("document.querySelector('#search')")
        return self.ff.js("decodeURIComponent(location.hash)")

    def test_6_find_a_macro_selects_the_category_of_the_brand(self):
        brands = {b.name: b.category for b in rules.BRANDS.values()}
        self.assertEqual(brands["Thundermail"], "Thundermail")
        self.assertEqual(brands["Thunderbird App Store Reviews"], "Thunderbird")
        self.assertEqual(self.pick_window("pick=987654&brand=Thundermail"), "#/?category=Thundermail")
        self.assertEqual(self.pick_window("pick=987654&brand=Thunderbird+App+Store+Reviews"), "#/?category=Thunderbird")
        # The agent can remove the category, and it does not come back.
        self.ff.js("location.hash = '#/?q=refund'")
        self.ff.js("location.hash = '#/'")
        self.ff.wait("document.querySelector('#search')")
        self.assertEqual(self.ff.js("location.hash"), "#/")
        # No category: a brand without one, an unknown brand, no macro of the
        # category, no ticket, and a text box outside Zendesk.
        donation = [m for m in CASES["macros"] if not m["title"].startswith("Thunder")]
        for query, macros in [("pick=987654&brand=Donor+Support", None), ("pick=987654&brand=Other", None),
                              ("pick=987654&brand=Thundermail", donation), ("brand=Thundermail", None),
                              ("insert=987654&frame=0&token=abc&brand=Thundermail", None)]:
            with self.subTest(query=query):
                self.assertEqual(self.pick_window(query, macros), "#/")

    def test_brands_match_python(self):
        # Issue #34: the two BRANDS tables are the same.
        got = self.draft_js("d.BRANDS")
        want = {k: {"key": b.key, "name": b.name, "brand_id": b.brand_id, "service": b.service,
                    "template_id": b.template_id, "category": b.category} for k, b in rules.BRANDS.items()}
        self.assertEqual(got, want)


    # --- "Fill in the copied macro draft" (issue #23) ---------------------------

    def fill(self, draft, query=""):
        """Run fillMacroDraft() in the fake clone form, and return its result, the events, and the form."""
        page = (HERE / "test_cases" / "fake_admin_macro_form.html").resolve().as_uri() + query
        self.ff.cmd("browsingContext.navigate", context=self.ff.context, url=page, wait="complete")
        self.ff.wait("window.ready")
        script = (HERE / "firefox_addon" / "fill_draft.js").read_text()
        result = self.ff.js(f"(() => {{ {script}\n return fillMacroDraft({json.dumps(draft)}); }})()")
        form = self.ff.js("""(() => { const d = document.querySelector('iframe').contentDocument;
            return { name: d.querySelector('[data-testid=main-section-input-name]').value,
                     description: d.querySelector('[data-testid=main-section-textarea-description]').value,
                     tags: [...d.querySelectorAll('#tags span')].map(s => s.firstChild.textContent.trim()) }; })()""")
        return result, self.ff.js("window.events"), form

    DRAFT = {"template_id": 42, "title": "Thundermail::Accounts - New", "description": "Use for new accounts",
             "reply_html": "<p>Hello {{ticket.requester.first_name}},</p><p>Read <a href=\"https://example.org\">this</a>.</p>",
             "tag": "macro_thundermail_accounts_new"}

    def test_7_fill_sets_every_field_and_never_creates(self):
        result, events, form = self.fill(self.DRAFT)
        self.assertEqual(result, {"ok": True, "filled": ["name", "description", "reply", "tag"], "problems": []})
        self.assertEqual(form, {"name": self.DRAFT["title"], "description": self.DRAFT["description"],
                                "tags": [self.DRAFT["tag"]]})
        self.assertIn(["setData", self.DRAFT["reply_html"]], events)
        self.assertIn(["input", "main-section-input-name"], events)
        self.assertNotIn(["create"], events)

    def test_8_fill_reports_what_it_could_not_fill(self):
        result, events, form = self.fill(self.DRAFT, "?editors=2&tags=stuck")
        self.assertFalse(result["ok"])
        self.assertEqual(result["filled"], ["name", "description"])
        self.assertEqual(result["problems"], ["The form has 2 reply editors, not one. Copy the reply by hand.",
                                              f"Remove the template tags, and add the tag {self.DRAFT['tag']} by hand."])
        self.assertNotIn(["create"], events)

    def test_9_parse_the_draft_of_the_draft_app(self):
        import new_macro_app as app
        draft = {"title": self.DRAFT["title"], "description": self.DRAFT["description"], "actions": [
            {"field": "comment_value_html", "value": self.DRAFT["reply_html"]},
            {"field": "current_tags", "value": self.DRAFT["tag"]}]}
        text = app.addon_draft(draft, 42)
        self.open("#files")
        script = (HERE / "firefox_addon" / "fill_draft.js").read_text()
        parse = lambda t: self.ff.js(f"(() => {{ {script}\n return parseMacroDraft({json.dumps(t)}); }})()")
        self.assertEqual(parse(text), self.DRAFT)
        self.assertIn("has no macro draft", parse("just some text"))
        self.assertIn("is damaged", parse(app.DRAFT_MARKER + "\n{not json"))
        self.assertIn("is incomplete", parse(app.DRAFT_MARKER + "\n" + json.dumps({**self.DRAFT, "tag": ""})))
        self.assertIn("is incomplete", parse(app.DRAFT_MARKER + "\n" + json.dumps({**self.DRAFT, "template_id": "42"})))

    def test_9_the_add_on_can_read_the_clipboard(self):
        # With clipboardRead, an add-on page reads the clipboard without a Paste button.
        self.open("#files")
        chrome = self.ff.cmd("browsingContext.getTree", **{"moz:scope": "chrome"})["contexts"][0]["context"]
        self.ff.js('Cc["@mozilla.org/widget/clipboardhelper;1"].getService(Ci.nsIClipboardHelper)'
                   '.copyString("draft text")', chrome)
        self.assertEqual(self.ff.js("navigator.clipboard.readText()"), "draft text")


    def copy_text(self, element_id, select=None):
        """Run copyEditableText() in the fake text boxes, and return its result and the copied texts."""
        page = (HERE / "test_cases" / "fake_text_boxes.html").resolve().as_uri()
        self.ff.cmd("browsingContext.navigate", context=self.ff.context, url=page, wait="complete")
        if select:
            self.ff.js(select)
        script = (HERE / "firefox_addon" / "draft_text.js").read_text()
        result = self.ff.js(f"(() => {{ {script}\n return readEditableText({json.dumps(element_id)}); }})()")
        text = result.pop("text", None)
        return result, [text] if text is not None else []

    def test_9_read_a_text_box_for_a_new_draft(self):
        self.assertEqual(self.copy_text("area"), ({"ok": True, "format": "text"},
                                                 ["Hello, plain text.\n\nSecond paragraph."]))
        self.assertEqual(self.copy_text("area", "document.getElementById('area').setSelectionRange(7, 12)"),
                         ({"ok": True, "format": "text"}, ["plain"]))
        # A rich text box gives HTML, so that the link stays.
        self.assertEqual(self.copy_text("rich"), ({"ok": True, "format": "html"}, [
            '<p>Read <a href="https://example.org/a">this <b>page</b></a>.</p><p>Bye.</p>']))
        select_link = ("(() => { const r = document.createRange(); "
                       "r.selectNodeContents(document.querySelector('#rich p')); getSelection().addRange(r); })()")
        self.assertEqual(self.copy_text("rich", select_link), ({"ok": True, "format": "html"}, [
            'Read <a href="https://example.org/a">this <b>page</b></a>.']))
        # CKEditor gives its clean data, without the markup of the editor.
        self.assertEqual(self.copy_text("ck"), ({"ok": True, "format": "html"}, ["<p>Editor <i>markup</i></p>"]))
        for element_id, words in (("empty", "is empty"), ("plain", "inside a text box"), ("missing", "inside the text box")):
            result, copied = self.copy_text(element_id)
            self.assertFalse(result["ok"])
            self.assertIn(words, result["message"])
            self.assertEqual(copied, [])


    # --- the JavaScript draft rules (issue #25) -----------------------------------

    def draft_js(self, expression):
        """Evaluate an expression with window.macroDraft of macro_draft.js in a plain page."""
        page = (HERE / "test_cases" / "fake_text_boxes.html").resolve().as_uri()
        if not self.ff.js("!!window.macroDraft"):
            self.ff.cmd("browsingContext.navigate", context=self.ff.context, url=page, wait="complete")
            self.ff.run((HERE / "firefox_addon" / "macro_draft.js").read_text())
        return self.ff.js(f"(() => {{ const d = window.macroDraft; return {expression}; }})()")

    def test_draft_rules_match_python(self):
        c = DRAFT_CASES
        self.ff.cmd("browsingContext.navigate", context=self.ff.context, url="about:blank", wait="complete")
        for key, fn, args, want in (("slug", "slug", ["text"], "slug"), ("strip_en_us", "stripEnUs", ["html"], "result"),
                                    ("word_count", "wordCount", ["html"], "count"), ("repr", "pyRepr", ["text"], "repr"),
                                    ("text_to_html", "textToHtml", ["text"], "html"),
                                    ("sanitize_html", "sanitizeHtml", ["html"], "result"),
                                    ("greeting", "greeting", ["template"], "greeting")):
            got = self.draft_js(f"{json.dumps(c[key])}.map(x => d.{fn}({', '.join('x.' + a for a in args)}))")
            for case, value in zip(c[key], got):
                with self.subTest(key=key, case=case[args[0]] if args[0] != "template" else case[args[0]]["id"]):
                    self.assertEqual(value, case[want])
        got = self.draft_js(f"{json.dumps(c['make_tag'])}.map(x => d.makeTag(d.BRANDS[x.brand], x.name))")
        self.assertEqual(got, [x["tag"] for x in c["make_tag"]])
        got = self.draft_js(f"{json.dumps(c['check_macro'])}.map(x => d.checkMacro(x.macro, new Set(x.titles)))")
        for case, value in zip(c["check_macro"], got):
            with self.subTest(check=case["label"]):
                self.assertEqual(value, case["problems"])

    def test_make_draft_matches_python(self):
        c = DRAFT_CASES
        self.ff.cmd("browsingContext.navigate", context=self.ff.context, url="about:blank", wait="complete")
        titles = sorted({m["title"].lower() for m in c["macros"] if m.get("title")})
        got = self.draft_js(f"{json.dumps(c['make_draft'])}.map(x => {{ const r = d.makeDraft(x.form, "
                            f"{json.dumps(c['macros'])}, new Set({json.dumps(titles)})); "
                            "return {errors: r.errors, draft: r.draft, problems: r.problems, ready: r.ready}; })")
        for case, value in zip(c["make_draft"], got):
            with self.subTest(form=case["label"]):
                self.assertEqual(value, {k: case[k] for k in ("errors", "draft", "problems", "ready")})


    def test_draft_page_from_a_text_box(self):
        reply = "We support IMAP.\n\nSee https://support.tb.pro/hc/en-us/articles/1-imap"
        self.open("#files")
        self.ff.js("browser.storage.local.clear()")
        # What background.js keeps after "Create a macro draft from this text".
        self.ff.js(f"browser.storage.session.set({{draftText: {{text: {json.dumps(reply)}, format: 'text'}}}})")
        self.open("#files")
        self.assertIsNone(self.ff.js("browser.storage.session.get('draftText').then(s => s.draftText || null)"))
        self.ff.js("window.macroSearchTest.load(%s, %s)" % (json.dumps({"macros": DRAFT_CASES["macros"]}),
                                                            json.dumps({"groups": [{"id": 1, "name": "Tier 1"}]})))
        self.ff.js("location.hash = '#/'")
        self.ff.wait("document.querySelector('a[href=\"#/draft\"]')")
        self.ff.js("location.hash = '#/draft'")
        self.ff.wait("document.getElementById('draft')")
        self.assertEqual(self.ff.js("document.getElementById('reply').value"), reply)
        self.assertIn("The text of the text box is in the Reply box.", self.ff.js("document.querySelector('.fast').textContent"))
        self.ff.js("""(() => { const f = document.getElementById('draft');
            f.brand.value = 'thundermail'; f.name.value = 'Thundermail::Accounts - IMAP support';
            f.description.value = 'Use for IMAP questions. Example: #1234'; f.requestSubmit(); })()""")
        self.ff.wait("document.querySelector('p.ok')")
        good = next(c for c in DRAFT_CASES["make_draft"] if c["label"] == "good text")
        ready = self.ff.js("browser.storage.session.get('readyDraft').then(s => s.readyDraft)")
        self.assertEqual(ready["template_id"], good["template_id"])
        self.assertEqual(ready["title"], "Thundermail::Accounts - IMAP support")
        self.assertEqual(ready["reply_html"], next(a["value"] for a in good["draft"]["actions"]
                                                   if a["field"] == "comment_value_html"))
        self.assertIn("macros/new?macro_id=%d" % good["template_id"],
                      self.ff.js("document.querySelector('ol.steps a').href"))

        # The download is the body of POST /api/v2/macros, as in ~/zendesk-data/drafts/.
        link = self.ff.js("(a => [a.download, decodeURIComponent(a.href.split(',')[1])])(document.querySelector('a.download'))")
        self.assertRegex(link[0], r"^\d{8}-\d{6}-thundermail_accounts_imap_support\.json$")
        self.assertEqual(link[1], json.dumps({"macro": good["draft"]}, indent=2, ensure_ascii=False) + "\n")

        # Remember is on, so the draft is in storage.local, and a new page lists it.
        saved = self.ff.js("browser.storage.local.get('drafts').then(s => s.drafts)")
        self.assertEqual([(d["title"], d["ready"]) for d in saved], [("Thundermail::Accounts - IMAP support", True)])
        self.open("#files")
        self.ff.js("window.macroSearchTest.load(%s, %s)" % (json.dumps({"macros": DRAFT_CASES["macros"]}),
                                                            json.dumps({"groups": [{"id": 1, "name": "Tier 1"}]})))
        self.ff.js("location.hash = '#/draft'")
        self.ff.wait("document.querySelector('ul.drafts button[data-action=open]')")
        self.assertEqual(self.ff.js("document.getElementById('name').value"), "")
        self.ff.js("document.querySelector('ul.drafts button[data-action=open]').click()")
        self.ff.wait("document.querySelector('p.ok')")
        self.assertEqual(self.ff.js("document.getElementById('name').value"), "Thundermail::Accounts - IMAP support")
        self.ff.js("document.querySelector('ul.drafts button[data-action=remove]').click()")
        self.ff.wait("!document.querySelector('ul.drafts')")
        self.ff.wait("browser.storage.local.get('drafts').then(s => s.drafts.length === 0)")
        # "Forget the files" removes the drafts with the macros.
        self.ff.js("browser.storage.local.set({drafts: [{saved_at: 'x', form: {}}], macros: {macros: []}})")
        self.ff.js("window.macroSearchHost.forget()")
        self.ff.wait("browser.storage.local.get().then(s => Object.keys(s).length === 0)")
        self.ff.js("browser.storage.session.clear()")


    def test_draft_page_keeps_the_formatting_of_a_paste(self):
        """Issue #48: a paste of formatted text goes into the Reply box as clean HTML."""
        self.open("#files")
        self.ff.js("browser.storage.local.clear()")
        self.ff.js("window.macroSearchTest.load(%s, %s)" % (json.dumps({"macros": DRAFT_CASES["macros"]}),
                                                            json.dumps({"groups": [{"id": 1, "name": "Tier 1"}]})))
        self.ff.js("location.hash = '#/'")
        self.ff.wait("document.querySelector('a[href=\"#/draft\"]')")
        self.ff.js("location.hash = '#/draft'")
        self.ff.wait("document.getElementById('draft')")
        # What Firefox puts on the clipboard for text copied from a rich text box.
        rich = ("<meta charset='utf-8'><!--StartFragment--><p>Hi there,</p><p>See <a href=\"https://example.org/a\">the guide</a> "
                "and <strong>this</strong>:</p><ul><li><span style=\"color:red\">one</span></li></ul><!--EndFragment-->")
        # Firefox drops the data of a script-made paste event, so the test gives the handler
        # a fake event with the same two members that it reads. The page listener only calls it.
        paste = """((html, plain) => { const box = document.getElementById('reply'); let prevented = false;
            window.macroDraft.page.paste({target: box, preventDefault() { prevented = true; },
                clipboardData: {getData: (type) => (type === 'text/html' ? html : plain)}});
            return prevented; })(%s, %s)"""
        self.assertTrue(self.ff.js(paste % (json.dumps(rich), json.dumps("Hi there,\n\nSee the guide"))))
        self.assertEqual(self.ff.js("document.getElementById('reply').value"),
                         '<p>Hi there,</p><p>See <a href="https://example.org/a">the guide</a> and <strong>this</strong>:</p>'
                         "<ul><li>one</li></ul>")
        self.assertEqual(self.ff.js("document.getElementById('draft').format.value"), "html")
        # A paste without HTML is left to Firefox.
        self.assertFalse(self.ff.js(paste % (json.dumps("only text"), json.dumps("only text"))))
        # Plain text in the box in the text format stays plain: the paste is left to Firefox.
        self.ff.js("(box => { box.value = 'Plain words'; box.setSelectionRange(11, 11); "
                   "document.getElementById('draft').format.value = 'text'; })(document.getElementById('reply'))")
        self.assertFalse(self.ff.js(paste % (json.dumps(rich), json.dumps("x"))))
        self.assertEqual(self.ff.js("document.getElementById('draft').format.value"), "text")

    # --- "Find a macro" outside a Zendesk ticket ---------------------------------

    def insert(self, element_id, text, html="", select=None):
        """Mark a fake text box, insert a reply, and return the results and the box."""
        page = (HERE / "test_cases" / "fake_text_boxes.html").resolve().as_uri()
        self.ff.cmd("browsingContext.navigate", context=self.ff.context, url=page, wait="complete")
        if select:
            self.ff.js(select)
        self.ff.run((HERE / "firefox_addon" / "insert_text.js").read_text())
        mark = self.ff.js(f"markTextBox({json.dumps(element_id)}, 'tok')")
        result = self.ff.js(f"insertMacroText('tok', {json.dumps(text)}, {json.dumps(html)})") if mark else None
        box = self.ff.js(f"(e => e && (e.value ?? e.innerHTML))(document.getElementById({json.dumps(element_id)}))")
        return mark, result, box

    def test_insert_a_reply_into_any_text_box(self):
        reply = "Hello {{ticket.requester.first_name}},\n\nRead this (https://example.org)."
        # A textarea: the reply replaces the selection, and the selection is the search query.
        mark, result, box = self.insert("area", reply, select="document.getElementById('area').setSelectionRange(7, 12)")
        self.assertEqual(mark, {"token": "tok", "selection": "plain"})
        self.assertEqual(result, {"ok": True})
        self.assertEqual(box, "Hello, " + reply + " text.\n\nSecond paragraph.")
        # A one-line input gets one line.
        mark, result, box = self.insert("line", reply, select="document.getElementById('line').setSelectionRange(8, 8)")
        self.assertEqual(box, "one line" + "Hello {{ticket.requester.first_name}}, Read this (https://example.org).")
        # A code editor (CodeMirror) gets the plain text, not the HTML.
        mark, result, box = self.insert("editor", "Typed reply", "<p>Hello</p>")
        self.assertEqual(result, {"ok": True})
        self.assertIn("Typed reply", box)
        self.assertNotIn("Hello", box)
        # A plain rich text box: the browser inserts the HTML.
        mark, result, box = self.insert("rich", reply, "<p>Inserted <b>reply</b></p>",
                                        select="(() => { const r = document.createRange(); r.selectNodeContents("
                                               "document.querySelector('#rich p')); getSelection().addRange(r); "
                                               "document.getElementById('rich').focus(); })()")
        self.assertIn("Inserted <b>reply</b>", box)
        self.assertNotIn("Read <a", box)
        # Not a text box, and a box without the mark.
        self.assertEqual(self.insert("plain", reply)[0], None)
        self.ff.run((HERE / "firefox_addon" / "insert_text.js").read_text())
        self.assertIn("The text box is gone", self.ff.js("insertMacroText('other', 'x', '')")["message"])

    def test_insert_buttons_in_the_find_a_macro_window(self):
        self.ff.cmd("browsingContext.navigate", context=self.ff.context,
                    url=f"moz-extension://{self.uuid}/search.html?insert=987654&frame=0&token=abc#/?q=refund", wait="complete")
        self.ff.wait("document.querySelector('#files')")
        self.ff.js("window.macroSearchTest.load(%s, %s)" % (json.dumps({"macros": CASES["macros"]}),
                                                            json.dumps({"groups": CASES["groups"]})))
        self.ff.js("location.hash = '#/?q=refund&view=table'")
        self.ff.wait("document.querySelector('button.apply')")
        self.assertEqual(self.ff.js("document.querySelector('button.apply').textContent"), "Insert")
        self.assertIn("puts the reply of the macro into the text box", self.ff.js("document.querySelector('.notice').textContent"))
        self.ff.js("document.querySelector('button.apply').click()")
        self.ff.wait("document.querySelector('p.error')")
        self.assertIn("Firefox could not reach the text box", self.ff.js("document.querySelector('p.error').textContent"))


if __name__ == "__main__":
    unittest.main()
