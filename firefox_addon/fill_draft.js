/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
"use strict";

// Fill the Admin Center clone form with a draft of new_macro_app.py (issue #23).
//
// new_macro_app.py copies a draft as DRAFT_MARKER on the first line and JSON
// on the second line. background.js reads the clipboard, checks the draft
// with parseMacroDraft(), and runs fillMacroDraft() in the page world of the
// form tab with browser.scripting.executeScript. The page world is necessary,
// because the reply editor is CKEditor 5, and only the page sees its
// ckeditorInstance. Each injected function must not use any outside name.
//
// The functions never click Create. The agent reads the form and clicks it.

const DRAFT_MARKER = "Zendesk macro draft for the Firefox add-on, version 1";

// The draft in a copied text, or a string that says what is wrong.
function parseMacroDraft(text, marker = DRAFT_MARKER) {
  const [first, ...rest] = String(text || "").trim().split("\n");
  if (first.trim() !== marker) {
    return "The clipboard has no macro draft. In the draft app, click " +
           '"Copy the draft for the Firefox add-on", and try again.';
  }
  let draft;
  try {
    draft = JSON.parse(rest.join("\n"));
  } catch (e) {
    return "The copied macro draft is damaged. Copy it again in the draft app.";
  }
  const strings = ["title", "description", "reply_html", "tag"];
  if (!draft || !Number.isSafeInteger(draft.template_id) ||
      strings.some((key) => typeof draft[key] !== "string" || !draft[key].trim())) {
    return "The copied macro draft is incomplete. Copy it again in the draft app.";
  }
  return draft;
}

// Fill the form. Returns { ok, filled, problems }.
async function fillMacroDraft(draft) {
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  // The form is in a same-origin iframe of Admin Center.
  const formDocument = () => {
    const frame = document.querySelector("iframe[data-testid=mountpoint-iframe]");
    const doc = frame && frame.contentDocument;
    return doc && doc.querySelector("[data-testid=main-section-input-name]") ? doc
      : document.querySelector("[data-testid=main-section-input-name]") ? document : null;
  };
  let doc = null;
  for (const end = Date.now() + 10000; !doc && Date.now() < end; await sleep(200)) doc = formDocument();
  if (!doc) {
    return { ok: false, filled: [], problems: ["The page has no macro form. Open the clone of the template, and try again."] };
  }
  const win = doc.defaultView;
  const $ = (testid) => doc.querySelector(`[data-testid=${testid}]`);
  const fire = (el, type) => el.dispatchEvent(new win.Event(type, { bubbles: true }));
  // A direct value change and input events, as after typing. React then sees a new value.
  const setValue = (el, value) => {
    const proto = el.localName === "textarea" ? win.HTMLTextAreaElement.prototype : win.HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(el, value);
    fire(el, "input");
    fire(el, "change");
  };
  const filled = [], problems = [];

  const name = $("main-section-input-name");
  setValue(name, draft.title);
  if (name.value === draft.title) filled.push("name");
  else problems.push("Copy the name by hand.");

  const description = $("main-section-textarea-description");
  if (description) {
    setValue(description, draft.description);
    if (description.value === draft.description) filled.push("description");
    else problems.push("Copy the description by hand.");
  } else {
    problems.push("The form has no description field. Copy the description by hand.");
  }

  const editors = doc.querySelectorAll(".ck-editor__editable");
  const editor = editors.length === 1 ? editors[0].ckeditorInstance : null;
  if (editor) {
    editor.setData(draft.reply_html);
    filled.push("reply");
  } else {
    problems.push(`The form has ${editors.length} reply editors, not one. Copy the reply by hand.`);
  }

  // Remove the tags of the template, then add the tag of the draft.
  for (let i = 0; i < 50 && $("tags-input-remove-tag"); i++) {
    $("tags-input-remove-tag").click();
    await sleep(100);
  }
  const tagInput = $("tags-input");
  if (tagInput && !$("tags-input-remove-tag")) {
    tagInput.focus();
    setValue(tagInput, draft.tag);
    for (const type of ["keydown", "keypress", "keyup"]) {
      tagInput.dispatchEvent(new win.KeyboardEvent(type, { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true }));
    }
    await sleep(500);
  }
  const tags = doc.querySelectorAll("[data-testid=tags-input-remove-tag]").length;
  if (tagInput && tags === 1) filled.push("tag");
  else problems.push(`Remove the template tags, and add the tag ${draft.tag} by hand.`);

  return { ok: problems.length === 0, filled, problems };
}

// A short message at the top of the page, for the result of a fill.
function showAddonMessage(text, ok) {
  const old = document.getElementById("zendesk-macro-search-message");
  if (old) old.remove();
  const box = document.createElement("div");
  box.id = "zendesk-macro-search-message";
  box.setAttribute("role", "status");
  box.textContent = text;
  box.style.cssText = "position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:2147483647;" +
    "max-width:40rem;padding:.6rem 1rem;border-radius:.4rem;font:15px/1.4 system-ui,sans-serif;" +
    "box-shadow:0 2px 8px rgba(0,0,0,.25);white-space:pre-line;" +
    (ok ? "background:#e6f4ea;color:#0d4f1f;border:1px solid #188038;" : "background:#fdecea;color:#7a1712;border:1px solid #c5221f;");
  document.body.append(box);
  setTimeout(() => box.remove(), ok ? 6000 : 15000);
}
