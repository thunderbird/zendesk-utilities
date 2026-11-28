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
// the macro in that ticket.
const pickTab = Number(new URLSearchParams(location.search).get("pick")) || 0;

window.macroSearchHost = Object.freeze({
  canApply: pickTab > 0,
  apply(title) {
    return browser.runtime.sendMessage({ type: "apply-macro", tabId: pickTab, title });
  },
  async restore() {
    const { macros, groups } = await browser.storage.local.get(["macros", "groups"]);
    return macros && Array.isArray(macros.macros) ? { macros, groups: groups || null } : null;
  },
  async remember(macros, groups) {
    await browser.storage.local.clear();
    await browser.storage.local.set(groups ? { macros, groups } : { macros });
  },
  forget() {
    return browser.storage.local.clear();
  },
});
