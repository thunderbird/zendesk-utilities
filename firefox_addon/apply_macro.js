/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
"use strict";

// Choose a macro in the "Apply macro" menu of a Zendesk ticket (issue #22).
// background.js runs this function in the ticket tab with
// browser.scripting.executeScript in the page world (world: "MAIN"), like the
// tests. It must not use any outside name.
//
// The agent web app shows no macro ID in the menu, so the function matches
// the title: an entry shows the last part of the title, an empty part, and
// the folders with " > " between them. It types the last part into the
// filter, and it clicks the one entry whose folders and name give the title.
// It never submits the ticket. Zendesk saves nothing until the agent submits.
async function applyMacroInZendesk(title) {
  const OPEN = '[data-test-id="ticket-footer-macro-menu-autocomplete-input"]';
  const MENU = '[data-test-id="ticket-footer-macro-menu"]';
  const ITEM = '[data-test-id="ticket-footer-macro-item"]';
  const CHANGED = "The Zendesk ticket page changed, so the add-on cannot use its Apply macro menu. " +
                  "Apply the macro by hand, and tell the maintainer.";
  const norm = (text) => text.split("::").map((part) => part.trim().replace(/\s+/g, " ")).join("::");
  // Zendesk hides the pages of other open tickets with visibility: hidden,
  // and getClientRects() still counts such an element (issue #34).
  const visible = (el) => el.checkVisibility({ visibilityProperty: true });
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const press = (el) => {
    for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click"]) {
      el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
    }
  };
  async function waitFor(find, ms = 5000) {
    for (const end = Date.now() + ms; Date.now() < end; await sleep(100)) {
      const found = find();
      if (found) return found;
    }
    return null;
  }
  // The folders and the name of an entry, joined as in the macro title.
  const entryTitle = (item) => {
    const parts = item.firstElementChild ? [...item.firstElementChild.children] : [];
    if (parts.length !== 3) return null;
    const name = parts[0].textContent.trim();
    const folders = parts[2].textContent.split(">").map((f) => f.trim()).filter((f) => f);
    return name ? norm([...folders, name].join("::")) : null;
  };

  // Zendesk keeps the pages of other open tickets hidden in the same page.
  const opener = [...document.querySelectorAll(OPEN)].find(visible);
  if (!opener) {
    return { ok: false, message: "This page has no Apply macro menu. Open a ticket, and try again." };
  }
  const wanted = norm(title);
  const name = wanted.split("::").pop();
  opener.scrollIntoView({ block: "nearest" });
  press(opener);
  const input = await waitFor(() => {
    const active = document.activeElement;
    return active && active.getAttribute("role") === "combobox" ? active : null;
  });
  if (!input) return { ok: false, message: CHANGED };

  // A direct value change and an input event, as after typing. React then
  // sees a new value and filters the menu.
  const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  setValue.call(input, name);
  input.dispatchEvent(new Event("input", { bubbles: true }));

  const close = () => input.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  const entries = () => {
    const menu = [...document.querySelectorAll(MENU)].find(visible);
    return menu ? [...menu.querySelectorAll(ITEM)] : [];
  };
  // Wait for a match. The list before the filter can still show for a moment.
  await waitFor(() => entries().some((item) => entryTitle(item) === wanted), 6000);
  const items = entries();
  if (items.some((item) => entryTitle(item) === null)) {
    close();
    return { ok: false, message: CHANGED };
  }
  const matches = items.filter((item) => entryTitle(item) === wanted);
  if (matches.length > 1) {
    close();
    return { ok: false, message: `Zendesk has ${matches.length} macros with the title "${title}". Apply the macro by hand.` };
  }
  if (!matches.length) {
    close();
    // The search page adds the date of the macro files (issue #36).
    return { ok: false, missingTitle: true, message: `Zendesk shows no macro with the title "${title}".` };
  }
  press(matches[0]);
  return { ok: true };
}

// The brand name of the open ticket, or "" (issue #34). background.js runs
// this function in the ticket tab, and the search window selects the
// category of the brand. A read-only check of the agent web app found the
// brand in the ticket sidebar, in a combobox with these data-test-id and
// data-garden-id values. It must not use any outside name.
function readTicketBrand() {
  const VALUE = '[data-test-id="ticket-system-field-brand-select"] [data-garden-id="dropdowns.combobox.value"]';
  // Zendesk keeps the pages of other open tickets in the same page, with
  // visibility: hidden. Without exactly one shown field, there is no brand.
  const shown = [...document.querySelectorAll(VALUE)].filter((el) => el.checkVisibility({ visibilityProperty: true }));
  return shown.length === 1 ? shown[0].textContent.trim().replace(/\s+/g, " ") : "";
}
