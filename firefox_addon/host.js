/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
"use strict";

// The storage of the add-on for search.js, the script of macro_search.html
// (issue #21). search.js calls remember() while "Remember the files on this
// computer" is selected, which is the default. storage.local is not
// encrypted, and it does not sync to other devices.
//
// In the small window of "Find a macro" (issue #22), the address has
// ?pick=<tab ID> of the ticket tab, and apply() asks background.js to choose
// the macro in that ticket. Outside a ticket, the address has
// ?insert=<tab ID>&frame=<frame ID>&token=<mark of the text box>, and apply()
// asks background.js to insert the reply of the macro (insert_text.js).
const params = new URLSearchParams(location.search);
const pickTab = Number(params.get("pick")) || 0;
const insertTab = Number(params.get("insert")) || 0;

// On a ticket, background.js adds &brand=<brand name of the ticket>, and the
// search page selects the category of that brand once (issue #34). The
// BRANDS table of macro_draft.js maps the brand to the category.
const ticketBrand = pickTab > 0 && window.macroDraft
  ? Object.values(window.macroDraft.BRANDS).find((b) => b.name === params.get("brand")) : null;

// The draft page of macro_draft.js (issue #25), at #/draft of the search page.
const draftPage = window.macroDraft ? window.macroDraft.page : null;

// "Add-on 1.5.0, build da74c2d" at the bottom of the search page (issue #30).
// build_firefox_addon.py writes the git commit into search.html.
const buildMeta = document.querySelector('meta[name="macro-search-build"]');
const build = `Add-on ${browser.runtime.getManifest().version}` +
  (buildMeta && buildMeta.content ? `, build ${buildMeta.content}` : "");

window.macroSearchHost = Object.freeze({
  draftPage,
  build,
  canApply: pickTab > 0 || insertTab > 0,
  insertMode: insertTab > 0,
  category: (ticketBrand && ticketBrand.category) || "",
  apply({ title, text, html }) {
    if (insertTab) {
      // The reply HTML of the macro, with only simple formatting (macro_draft.js).
      const clean = html && window.macroDraft ? window.macroDraft.sanitizeHtml(html) : "";
      return browser.runtime.sendMessage({ type: "insert-macro", tabId: insertTab, frameId: Number(params.get("frame")) || 0,
                                           token: params.get("token") || "", text, html: clean });
    }
    return browser.runtime.sendMessage({ type: "apply-macro", tabId: pickTab, title });
  },
  async restore() {
    if (draftPage) await draftPage.init();
    const { macros, groups } = await browser.storage.local.get(["macros", "groups"]);
    return macros && Array.isArray(macros.macros) ? { macros, groups: groups || null } : null;
  },
  async remember(macros, groups) {
    // Only the files: the saved drafts of the draft page stay.
    await browser.storage.local.remove(["macros", "groups"]);
    await browser.storage.local.set(groups ? { macros, groups } : { macros });
  },
  // Everything: the files and the saved drafts.
  forget() {
    return browser.storage.local.clear();
  },
});
