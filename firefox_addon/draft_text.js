/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
"use strict";

// "Create a macro draft from this text" (issue #23): copy the text of the
// text box that the agent right-clicked, or only its selected part.
// background.js runs this function as a content script in the frame of the
// click, then opens new_macro_app.py, where the agent pastes the text.
// A rich text box gives HTML, so that links and paragraphs stay. It must not
// use any outside name.
async function copyEditableText(targetElementId) {
  const el = browser.menus.getTargetElement(targetElementId);
  if (!el) return { ok: false, message: "Right-click inside the text box, and try again." };
  let text, format;
  if (el.localName === "textarea" || el.localName === "input") {
    const { selectionStart: start, selectionEnd: end, value } = el;
    text = start !== end ? value.slice(start, end) : value;
    format = "text";
    if (!text.trim()) return { ok: false, message: "The text box is empty." };
  } else {
    let root = el;
    while (root.parentElement && root.parentElement.isContentEditable) root = root.parentElement;
    if (!root.isContentEditable) return { ok: false, message: "Right-click inside a text box, and try again." };
    const sel = window.getSelection();
    const range = sel.rangeCount && !sel.isCollapsed ? sel.getRangeAt(0) : null;
    if (range && root.contains(range.commonAncestorContainer)) {
      const box = document.createElement("div");
      box.append(range.cloneContents());
      if (!box.textContent.trim()) return { ok: false, message: "The selection has no text." };
      text = box.innerHTML;
    } else {
      if (!root.textContent.trim()) return { ok: false, message: "The text box is empty." };
      // CKEditor 5 (the Zendesk reply box) gives clean HTML without its own markup.
      const editor = root.wrappedJSObject && root.wrappedJSObject.ckeditorInstance;
      text = editor ? String(editor.getData()) : root.innerHTML;
    }
    format = "html";
  }
  await navigator.clipboard.writeText(text);
  return { ok: true, format };
}
