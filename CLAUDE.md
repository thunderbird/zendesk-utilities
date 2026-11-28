# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```sh
uv run python -m unittest                                   # all tests, offline
uv run python -m unittest test_scrape_macros.Saving         # one test class
uv run --with playwright python -m unittest test_macro_search_html   # HTML app in Firefox
uv run test_cases/generate.py                               # rewrite shared test cases
uv run scrape_macros.py --login                             # Roland signs in by hand
uv run scrape_macros.py --limit 3                           # trial download
uv run macro_search.py --open                               # search app on 127.0.0.1:8765
uv run new_macro.py --brand tfa --name ... --description ... --file r.html --dry-run
uv run new_macro_app.py --open                              # draft app on 127.0.0.1:8766
uv run build_firefox_addon.py                               # Firefox add-on into ~/zendesk-addon/
uv run --with websockets python -m unittest test_firefox_addon   # add-on in Firefox
```

Use `uv` for all Python work. Each script has a PEP 723 inline metadata block for its dependencies. There is no `pyproject.toml`.

## Architecture

`scrape_macros.py` downloads the shared macros of `tbpro.zendesk.com` (GitHub issue #1). There is no API token yet. The Zendesk agent web app reads `/api/v2/` with its session cookie, so the script sends the same GET requests from a signed-in Firefox context. The saved JSON is the official API response with no changes. In 2027 the plan is to switch to token authentication, and only the request authentication will change.

Playwright drives the installed Firefox release (`/Applications/Firefox.app`) over WebDriver BiDi with `channel="moz-firefox"`. Do not switch to the bundled Playwright Firefox, because it is a patched Nightly build.

All requests go through `ctx.request`, not `fetch()` inside a page, as in thunderbird/sumo-linter `tools/scrape/scrape.mjs`. Tests replace `ctx.request` with a fake object, and Playwright is imported only inside `main()`. So the tests need no browser.

`scrape_macros.py` also downloads `GET /api/v2/groups.json?exclude_deleted=false`. Some macros are restricted to deleted groups, and the list omits those groups by default.

`macro_search.py` (issue #3) uses only the standard library. It loads `macros.json` and `groups.json`, builds an in-memory SQLite FTS5 index, and serves HTML from `http.server`. `fts_query()` puts every user term in double quotes, so FTS5 syntax in the input has no effect. Every macro value goes through `esc()` or `marked()`. The CSP allows one script only, `COPY_SCRIPT` for the title copy buttons (issue #20), by its SHA-256 hash. After a change to `COPY_SCRIPT`, make the same change in the copy handler of `macro_search.html`. The tab icon `FAVICON` is `firefox_addon/icon.svg` as a `data:` URL, so the CSP has `img-src data:`, and `macro_search.html` has the same link. `new_macro_app.py` has a pink pencil (`ICON_SVG`) in the same way. The server binds `127.0.0.1` and refuses requests with another `Host` header, to block DNS rebinding.

`new_macro.py` (issue #6) builds a draft from the brand template in `macros.json` (template actions, new reply and tag) and checks it with `macro_rules.check_macro()`. The rules restate the private playbook, so never copy playbook text, names, or internal links into this public repository. `macro_ui.py` holds all Admin Center automation. In the macro form iframe, `Locator.fill()` fails over WebDriver BiDi, so the module types key by key, and it sets the reply through the CKEditor 5 `ckeditorInstance`. Test changes to `macro_ui.py` with `fill_form()` only. `submit()` creates a real macro in production Zendesk. Issue #7 replaces `macro_ui.py` with `POST /api/v2/macros`.

`new_macro_app.py` is the draft part of `new_macro.py` as a standard-library web app. Its CSP allows only `COPY_SCRIPT` of `macro_search.py`. It reuses the functions of `new_macro.py`, so keep both on the same draft rules. It never writes to Zendesk: it shows the values to copy into the Admin Center clone. It reads URLs with `urllib` and no cookies. Besides the Host check of `macro_search.py`, every POST must have an `Origin` of the app itself, which blocks cross-site form posts. For this reason the referrer policy is `same-origin`, because `no-referrer` makes the browser send `Origin: null`.

`macro_search.html` (issue #9) is the same search app as one file for colleagues. It repeats the "query and matching" section, the index, and the rendering of `macro_search.py` in JavaScript, and it reproduces the FTS5 `bm25()` formula, so both apps rank the same way. Keep the two apps synchronized: every change to search, ranking, filters, highlights, escaping, or CSS goes into both files in the same pull request. Add the case to `test_cases/generate.py`, run it, and read the diff of `test_cases/search.json`. `test_shared_cases.py` runs the cases against Python, and `test_macro_search_html.py` runs them in Firefox. After any change to the inline script, update the `script-src 'sha256-…'` value in the CSP. The failing test prints the new value. The page must never use the network, `localStorage`, or inline event handlers.

The Firefox add-on (issue #21) is made from `macro_search.html` by `build_firefox_addon.py`, so never copy the search code into `firefox_addon/`. An add-on page cannot run an inline script, so the build moves the script into `search.js` and loads `firefox_addon/host.js` first. `host.js` defines `window.macroSearchHost`, the only code that uses `browser.storage.local`. The page saves files while "Remember the files on this computer" is selected. Roland made it on by default on 2026-11-28 (issue #21 first had it off). The add-on is unsigned until 2027. Its permissions are `storage`, `menus`, `activeTab`, and `scripting`, with no host permission. "Find a macro" (issue #22) is a menu item in editable areas of `tbpro.zendesk.com/agent/*` and the Alt+Shift+M command (Command+Shift+M on macOS: Firefox reads Option+Shift+M as the character "Â", and macOS used Control+Shift+M on Roland's Mac). It opens `search.html?pick=<tab ID>` in a popup window, where `host.js` shows "Apply" buttons. `background.js` then runs `applyMacroInZendesk()` of `firefox_addon/apply_macro.js` in the ticket tab. That function types the name into Zendesk's "Apply macro" filter and clicks the one `ticket-footer-macro-item` whose folders (split at ` > `) and name give the title, because the menu shows no macro ID. It never submits a ticket or calls the API. `test_cases/fake_zendesk_ticket.html` copies the menu structure for the tests. If Zendesk changes the menu, check the real page read-only first (open the menu, type, Escape), and update both files. "Fill in the copied macro draft" (issue #23) needs `clipboardRead`. `new_macro_app.py` copies `DRAFT_MARKER` and a JSON line with the copy button script of `macro_search.py`. On the clone form, the menu item or the same shortcut runs `parseMacroDraft()` in `background.js` and `fillMacroDraft()` of `firefox_addon/fill_draft.js` in the page world, because only the page sees the CKEditor `ckeditorInstance`. The form is in a same-origin `iframe[data-testid=mountpoint-iframe]`. The add-on fills only the clone of the draft's template, never clicks Create, and reports every field that it could not fill. `test_cases/fake_admin_macro_form.html` copies the form for the tests. "Create a macro draft from this text" is a menu item of every editable area. `copyEditableText()` of `firefox_addon/draft_text.js` copies the text (or the selection) with `clipboardWrite`, as HTML for a rich text box (CKEditor `getData()` through `wrappedJSObject`), and the add-on opens `http://127.0.0.1:8766/?from=addon&format=text|html`. The address chooses only the format and a notice, never text, and the agent pastes. `test_cases/fake_text_boxes.html` stands in for the text boxes and the content script API. `test_firefox_addon.py` installs it over WebDriver BiDi with `MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1`, in a temporary profile only. BiDi `input.setFiles` fails in add-on pages, so the test uses a `DataTransfer`. The default build folder is `~/zendesk-addon/firefox-addon`, because macOS stopped Firefox from reading add-on files in `~/Documents` (the page stayed empty). Keep `"default_area": "navbar"`, or Firefox hides the button in the Extensions menu.

## Data location

Never write macros, cookies, or the Firefox profile into this repository or into a folder that iCloud syncs. The defaults are `~/zendesk-data/macros` and `~/zendesk-data/firefox-profile`. `unsafe_location()` enforces this rule. Do not weaken it.
