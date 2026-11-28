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

HERE = Path(__file__).parent
CASES = json.loads((HERE / "test_cases" / "search.json").read_text(encoding="utf-8"))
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
        self.assertEqual(self.manifest["permissions"], ["storage", "menus", "activeTab", "scripting"])
        self.assertEqual(self.manifest["background"]["scripts"], ["apply_macro.js", "background.js"])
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
                         ['<script src="host.js">', '<script src="search.js">'])
        self.assertNotIn("<script>", page)
        self.assertNotRegex(page, r"<[^>]+\son[a-z]+=")
        # Except for the scripts and the CSP, the page is macro_search.html.
        page = page.replace("<!-- Made by build_firefox_addon.py from macro_search.html. Do not edit. -->\n", "", 1)
        page = page.replace('<script src="host.js"></script><script src="search.js"></script>', "SCRIPT")
        page = page.replace('<link rel="icon" href="icon.svg">\n', "", 1)
        self.assertEqual(page.replace("script-src 'self'; img-src 'self'", "CSP"),
                         build.CSP_HASH.sub("CSP", build.SCRIPT.sub("SCRIPT", SOURCE)))

    def test_only_host_js_uses_browser_storage(self):
        for name in ("search.js", "background.js", "apply_macro.js"):
            self.assertNotIn("browser.storage", (self.out / name).read_text())

    def test_background_never_submits_or_calls_the_api(self):
        for name in ("background.js", "apply_macro.js"):
            text = (self.out / name).read_text()
            for word in ("fetch(", "XMLHttpRequest", "/api/v2", "submit"):
                self.assertNotIn(word, text.replace("submits the ticket", "").replace("until the agent submits", ""))
        self.assertIn("browser.storage.local", (self.out / "host.js").read_text())

    def test_xpi_holds_the_files(self):
        with zipfile.ZipFile(self.xpi) as z:
            self.assertEqual(sorted(z.namelist()), sorted(p.name for p in self.out.iterdir()))
        for name in ("apply_macro.js", "background.js", "host.js", "icon.svg"):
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
        self.assertIn("shows no macro with the title", result["message"])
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


if __name__ == "__main__":
    unittest.main()
