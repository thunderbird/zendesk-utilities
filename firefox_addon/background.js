/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
"use strict";

// The toolbar button opens the search app in a new tab (issue #21). On a
// Zendesk ticket, the "Find a macro" menu item of the reply box and the
// keyboard shortcut open the search in a small window, and its "Apply"
// buttons choose a macro in the ticket (issue #22). On the Admin Center
// clone form, the "Fill in the copied macro draft" menu item and the same
// shortcut fill the form with a draft of new_macro_app.py (issue #23).
// applyMacroInZendesk() and readTicketBrand() come from apply_macro.js, and parseMacroDraft(),
// fillMacroDraft(), and showAddonMessage() from fill_draft.js. The manifest
// loads both files first. "Create a macro draft from this text", in any text
// box, reads the text with readEditableText() of draft_text.js, keeps it in
// storage.session (memory only), and opens the draft page of the add-on
// (issue #25).
//
// The add-on has no host permission. A click on the menu item or the
// shortcut gives it access to that one tab (activeTab) until the tab loads
// another page.

const TICKET = /^https:\/\/tbpro\.zendesk\.com\/agent\/tickets\/\d+/;
const CLONE_FORM = /^https:\/\/tbpro\.zendesk\.com\/admin\/workspaces\/agent-workspace\/macros\/new\?(?:.*&)?macro_id=(\d+)/;
const PAGE = browser.runtime.getURL("search.html");

browser.runtime.onInstalled.addListener(() => {
  // On a Zendesk ticket, "Find a macro" applies the macro. In any other text
  // box, it inserts the reply of the macro (insert_text.js).
  browser.menus.create({ id: "find-macro", title: "Find a macro", contexts: ["editable"] });
  browser.menus.create({
    id: "fill-draft",
    title: "Fill in the copied macro draft",
    contexts: ["all"],
    documentUrlPatterns: ["https://tbpro.zendesk.com/admin/workspaces/agent-workspace/macros/*"],
  });
  browser.menus.create({ id: "create-draft", title: "Create a macro draft from this text", contexts: ["editable"] });
});

async function createDraft(info, tab) {
  let result;
  try {
    [{ result }] = await browser.scripting.executeScript({
      target: { tabId: tab.id, frameIds: [info.frameId || 0] },
      func: readEditableText, args: [info.targetElementId],
    });
  } catch (e) {
    result = { ok: false, message: `Firefox could not read this text box: ${e.message}` };
  }
  if (!result || !result.ok) {
    await message(tab.id, (result && result.message) || "Firefox could not read the text.", false);
    return;
  }
  await browser.storage.session.set({ draftText: { text: result.text, format: result.format } });
  await browser.tabs.create({ url: `${PAGE}#/draft` });
}

async function message(tabId, text, ok) {
  await browser.scripting.executeScript({ target: { tabId }, func: showAddonMessage, args: [text, ok] });
}

async function fillDraft(tab) {
  const form = CLONE_FORM.exec(tab.url || "");
  if (!form) {
    await message(tab.id, "Open the clone of the template with the link of the draft app, and try again.", false);
    return;
  }
  // A draft copied in new_macro_app.py comes first, then the last ready
  // draft of the add-on's draft page (issue #25).
  let text = "";
  try {
    text = await navigator.clipboard.readText();
  } catch (e) {
    text = "";
  }
  let draft = parseMacroDraft(text);
  if (typeof draft === "string" && !text.trim().startsWith(DRAFT_MARKER)) {
    const { readyDraft } = await browser.storage.session.get("readyDraft");
    if (readyDraft) draft = readyDraft;
    else draft = "There is no macro draft. Make one on the draft page of the add-on, or copy one in the draft app.";
  }
  if (typeof draft === "string") {
    await message(tab.id, draft, false);
    return;
  }
  if (Number(form[1]) !== draft.template_id) {
    await message(tab.id, `This form is a clone of macro ${form[1]}, but the draft needs template ` +
                          `${draft.template_id}. Open the clone link of the draft app.`, false);
    return;
  }
  let result;
  try {
    [{ result }] = await browser.scripting.executeScript({
      target: { tabId: tab.id }, world: "MAIN", func: fillMacroDraft, args: [draft],
    });
  } catch (e) {
    await message(tab.id, `Firefox could not fill the form: ${e.message}`, false);
    return;
  }
  const done = result.filled.length ? `Filled in: ${result.filled.join(", ")}.` : "Nothing was filled in.";
  await message(tab.id, result.ok ? `${done} Read the form, and click Create.`
                                  : `${done}\n${result.problems.join("\n")}`, result.ok);
}

const popup = (query) => browser.windows.create({ type: "popup", url: `${PAGE}?${query}`, width: 1000, height: 760 });

// `info` is set after a click on the menu item, and null after the shortcut
// or the toolbar button.
async function openSearch(tab, info = null) {
  if (tab && CLONE_FORM.test(tab.url || "")) return fillDraft(tab);
  if (tab && TICKET.test(tab.url || "")) return popup(`pick=${tab.id}${await ticketBrand(tab.id)}`);
  if (tab && (await openInsert(tab, info))) return undefined;
  if (info) return message(tab.id, "Right-click inside a text box, and choose Find a macro again.", false).catch(() => {});
  return browser.tabs.create({ url: PAGE });
}

// "&brand=<name>" with the brand of the ticket, for the category that the
// search window selects (issue #34). Without a brand, the window selects none.
async function ticketBrand(tabId) {
  try {
    const [{ result }] = await browser.scripting.executeScript({ target: { tabId }, func: readTicketBrand });
    return result ? `&${new URLSearchParams({ brand: result })}` : "";
  } catch (e) {
    return "";
  }
}

// Mark the text box, and open the search window in insert mode.
async function openInsert(tab, info) {
  const frameId = info ? info.frameId || 0 : 0;
  const token = Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");
  let mark = null;
  try {
    [{ result: mark }] = await browser.scripting.executeScript({
      target: { tabId: tab.id, frameIds: [frameId] }, func: markTextBox,
      args: [info ? info.targetElementId : null, token],
    });
  } catch (e) {
    mark = null;
  }
  if (!mark) return false;
  const q = mark.selection ? `#/?${new URLSearchParams({ q: mark.selection })}` : "";
  await popup(`insert=${tab.id}&frame=${frameId}&token=${token}${q}`);
  return true;
}

browser.action.onClicked.addListener(() => openSearch(null));
browser.menus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === "find-macro") openSearch(tab, info);
  if (info.menuItemId === "fill-draft") fillDraft(tab);
  if (info.menuItemId === "create-draft") createDraft(info, tab);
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
  // The page world, as for fillMacroDraft(): Zendesk did not react to the
  // clicks of a content script, but the same clicks from the page world work.
  try {
    [{ result }] = await browser.scripting.executeScript({
      target: { tabId }, world: "MAIN", func: applyMacroInZendesk, args: [title],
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

async function insertInTab(tabId, frameId, token, text, html, sender) {
  const again = "Right-click in the text box, and choose Find a macro again.";
  let tab, result;
  try {
    tab = await browser.tabs.get(tabId);
    [{ result }] = await browser.scripting.executeScript({
      target: { tabId, frameIds: [frameId] }, world: "MAIN", func: insertMacroText, args: [token, text, html],
    });
  } catch (e) {
    return { ok: false, message: `Firefox could not reach the text box: ${e.message}. ${again}` };
  }
  if (!result || !result.ok) return result || { ok: false, message: `The page did not answer. ${again}` };
  await browser.tabs.update(tabId, { active: true });
  await browser.windows.update(tab.windowId, { focused: true });
  if (sender.tab) browser.windows.remove(sender.tab.windowId);
  return result;
}

browser.runtime.onMessage.addListener((message, sender) => {
  if (sender.id !== browser.runtime.id || !message) return undefined;
  if (message.type === "apply-macro") return applyInTab(Number(message.tabId), String(message.title), sender);
  if (message.type === "insert-macro") {
    return insertInTab(Number(message.tabId), Number(message.frameId) || 0, String(message.token),
                       String(message.text), String(message.html || ""), sender);
  }
  return undefined;
});
