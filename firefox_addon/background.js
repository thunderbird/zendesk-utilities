/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
"use strict";

// The toolbar button opens the search app in a new tab (issue #21). On a
// Zendesk ticket, the "Find a macro" menu item of the reply box and the
// keyboard shortcut open the search in a small window, and its "Apply"
// buttons choose a macro in the ticket (issue #22). applyMacroInZendesk()
// comes from apply_macro.js, which the manifest loads first.
//
// The add-on has no host permission. A click on the menu item or the
// shortcut gives it access to that one tab (activeTab) until the tab loads
// another page.

const TICKET = /^https:\/\/tbpro\.zendesk\.com\/agent\/tickets\/\d+/;
const PAGE = browser.runtime.getURL("search.html");

browser.runtime.onInstalled.addListener(() => {
  browser.menus.create({
    id: "find-macro",
    title: "Find a macro",
    contexts: ["editable"],
    documentUrlPatterns: ["https://tbpro.zendesk.com/agent/*"],
  });
});

async function openSearch(tab) {
  if (tab && TICKET.test(tab.url || "")) {
    await browser.windows.create({ type: "popup", url: `${PAGE}?pick=${tab.id}`, width: 1000, height: 760 });
  } else {
    await browser.tabs.create({ url: PAGE });
  }
}

browser.action.onClicked.addListener(() => openSearch(null));
browser.menus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === "find-macro") openSearch(tab);
});
browser.commands.onCommand.addListener((name, tab) => {
  if (name === "find-macro") openSearch(tab);
});

async function applyInTab(tabId, title, sender) {
  const again = "Right-click in the reply box of the ticket, and choose Find a macro again.";
  let tab, result;
  try {
    tab = await browser.tabs.get(tabId);
  } catch (e) {
    return { ok: false, message: `The ticket tab is closed. ${again}` };
  }
  // Without access to the tab, Firefox does not show its address.
  if (!TICKET.test(tab.url || "")) {
    return { ok: false, message: `The add-on has no access to a ticket in that tab any more. ${again}` };
  }
  try {
    [{ result }] = await browser.scripting.executeScript({
      target: { tabId }, func: applyMacroInZendesk, args: [title],
    });
  } catch (e) {
    return { ok: false, message: `Firefox could not reach the ticket: ${e.message}. ${again}` };
  }
  if (!result || !result.ok) return result || { ok: false, message: `The ticket did not answer. ${again}` };
  await browser.tabs.update(tabId, { active: true });
  await browser.windows.update(tab.windowId, { focused: true });
  if (sender.tab) browser.windows.remove(sender.tab.windowId);
  return result;
}

browser.runtime.onMessage.addListener((message, sender) => {
  if (sender.id !== browser.runtime.id || !message || message.type !== "apply-macro") return undefined;
  return applyInTab(Number(message.tabId), String(message.title), sender);
});
