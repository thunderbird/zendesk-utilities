/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
"use strict";

// "Find a macro" outside a Zendesk ticket: insert the reply of a macro into
// the text box that the agent right-clicked, or that has the focus at the
// shortcut. background.js runs these functions with executeScript. Each one
// must not use any outside name.

// Mark the text box with a random token, so that the insert finds it after
// the agent picked a macro in the search window. Returns the token and the
// selected text, which becomes the search query.
function markTextBox(targetElementId, token) {
  let el = targetElementId !== null && typeof browser !== "undefined" && browser.menus
    ? browser.menus.getTargetElement(targetElementId) : document.activeElement;
  if (!el) return null;
  let selection = "";
  if (el.localName === "textarea" || (el.localName === "input" && /^(text|search|email|url|)$/.test(el.type || ""))) {
    selection = el.value.slice(el.selectionStart || 0, el.selectionEnd || 0);
  } else {
    while (el.parentElement && el.parentElement.isContentEditable) el = el.parentElement;
    if (!el.isContentEditable) return null;
    selection = String(window.getSelection() || "");
  }
  for (const old of document.querySelectorAll("[data-macro-search-target]")) old.removeAttribute("data-macro-search-target");
  el.setAttribute("data-macro-search-target", token);
  return { token, selection: selection.trim().slice(0, 200) };
}

// Insert the reply at the cursor, or in place of the selection. This runs in
// the page world, so that the editor of the page gets its own events.
function insertMacroText(token, text, html) {
  const el = [...document.querySelectorAll("[data-macro-search-target]")].find((e) => e.getAttribute("data-macro-search-target") === token);
  if (!el) return { ok: false, message: "The text box is gone. Right-click it again, and choose Find a macro." };
  el.removeAttribute("data-macro-search-target");
  el.focus();
  if (el.localName === "textarea" || el.localName === "input") {
    const start = el.selectionStart ?? el.value.length, end = el.selectionEnd ?? start;
    el.setRangeText(el.localName === "input" ? text.replace(/\s*\n\s*/g, " ") : text, start, end, "end");
    el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
    return { ok: true };
  }
  // A rich text box: the browser's own insert command, which editors such as
  // CodeMirror and ProseMirror see as typing. Firefox drops the data of a
  // paste event that a script makes, so a fake paste does not work. A code
  // editor or a plain-text box gets the plain text, and so does a box that
  // refuses the HTML.
  // Without a cursor in the box, insert at its end.
  const sel = window.getSelection();
  if (!sel.rangeCount || !el.contains(sel.getRangeAt(0).commonAncestorContainer)) {
    const range = document.createRange();
    range.selectNodeContents(el);
    range.collapse(false);
    sel.removeAllRanges();
    sel.addRange(range);
  }
  const plainOnly = el.getAttribute("contenteditable") === "plaintext-only" ||
    !!el.closest(".cm-editor, .CodeMirror, .monaco-editor, .ace_editor");
  const before = el.innerHTML;
  if (html && !plainOnly) document.execCommand("insertHTML", false, html);
  if (el.innerHTML === before) document.execCommand("insertText", false, text);
  if (el.innerHTML === before) {
    return { ok: false, message: "The text box did not accept the reply. Copy the reply from the macro page instead." };
  }
  return { ok: true };
}
