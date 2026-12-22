/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */
"use strict";

// The macro draft rules of macro_rules.py and new_macro.py in JavaScript, and
// the draft page of the add-on (issue #25). The rules restate the team's
// private playbook in our own words. Never copy playbook text here.
//
// Keep the rules the same as the Python rules: every change goes into both
// languages in the same pull request. test_cases/generate_draft.py writes
// test_cases/draft.json from the Python rules, and test_firefox_addon.py runs
// the cases here. Known difference: Python compares titles with casefold(),
// JavaScript with toLowerCase(), which differ for a few letters, such as "ß".
//
// The similar-macro check (new_macro.similar_macros) is in the search code of
// macro_search.html, because it uses the search index.
(() => {
  // --- macro_rules.py ---------------------------------------------------------

  // `category`: the title category that "Find a macro" selects on a ticket of
  // the brand (issue #34, host.js). null = the macros have many categories.
  const BRANDS = Object.freeze({
    thundermail: { key: "thundermail", name: "Thundermail", brand_id: 38173138875795, service: "thundermail", template_id: 42980135784467, category: "Thundermail" },
    donors: { key: "donors", name: "Donor Support", brand_id: 43075490201747, service: "donors", template_id: null, category: null },
    tfa: { key: "tfa", name: "Thunderbird App Store Reviews", brand_id: 48140619564819, service: "tfa", template_id: 50467223418771, category: "Thunderbird" },
  });
  const NAME_RE = /^[^:]+(?:::[^:]+)+ - [^:]+$/;
  const TAG_FIELDS = ["current_tags", "set_tags"];
  const REQUIRED = [[["brand_id"], "the brand"], [["custom_status_id", "status"], "the ticket status"],
                    [["comment_mode_is_public"], "the comment mode"], [["group_id"], "the group"]];
  const LONG_REPLY_WORDS = 250;
  const EN_US_RE = /(\/hc|support\.mozilla\.org)\/en-us(?=\/)/gi;
  const FILL_IN_RE = /\[\[[^[\]]*\]\]/g;

  const actionValues = (macro, ...fields) => (macro.actions || [])
    .filter((a) => a && typeof a === "object" && fields.includes(a.field)).map((a) => pyStr(a.value));
  const tagsOf = (macro) => actionValues(macro, ...TAG_FIELDS).flatMap(pySplit);
  const brandOf = (macro) => {
    const ids = actionValues(macro, "brand_id");
    return Object.values(BRANDS).find((b) => ids.length && ids[0] === String(b.brand_id)) || null;
  };
  const stripEnUs = (html) => html.replace(EN_US_RE, "$1");
  const slug = (text) => text.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  const makeTag = (brand, name) => `macro_${brand.service}_${slug(name.includes("::") ? name.slice(name.indexOf("::") + 2) : name)}`;
  const wordCount = (htmlText) => pySplit(htmlText.replace(/<[^>]+>/g, " ")).length;

  // Python str(), str.split() and repr() for the values and messages of the rules.
  function pyStr(value) {
    if (value === null || value === undefined) return "None";
    if (value === true) return "True";
    if (value === false) return "False";
    return String(value);
  }
  function pySplit(text) {
    return text.split(/[\s\x1c-\x1f]+/u).filter((w) => w);
  }
  function pyRepr(text) {
    const quote = text.includes("'") && !text.includes('"') ? '"' : "'";
    const hex = (c, n) => c.codePointAt(0).toString(16).padStart(n, "0");
    const body = [...text].map((c) => {
      if (c === "\\") return "\\\\";
      if (c === quote) return "\\" + c;
      if (c === "\n") return "\\n";
      if (c === "\r") return "\\r";
      if (c === "\t") return "\\t";
      if (/[\p{C}\p{Zl}\p{Zp}]/u.test(c) || (c !== " " && /\p{Zs}/u.test(c))) {
        const code = c.codePointAt(0);
        return code <= 0xff ? "\\x" + hex(c, 2) : code <= 0xffff ? "\\u" + hex(c, 4) : "\\U" + hex(c, 8);
      }
      return c;
    }).join("");
    return quote + body + quote;
  }

  // Problems with a macro, by playbook rule number. rule 0 = a note.
  function checkMacro(macro, existingTitles = new Set()) {
    const problems = [];
    const add = (rule, message, blocking = true) => problems.push({ rule, message, blocking });
    const title = pyStr(macro.title || "").trim();
    if (existingTitles.has(title.toLowerCase())) add(1, `a macro named ${pyRepr(title)} already exists`);
    if (!NAME_RE.test(title)) add(2, `name ${pyRepr(title)} does not match 'Category::Subcategory - Macro name'`);
    if (!pyStr(macro.description || "").trim()) add(3, "the description is empty");

    const replies = actionValues(macro, "comment_value_html", "comment_value");
    if (!replies.some((r) => r.trim())) {
      add(4, "the macro adds no reply");
    } else {
      const words = replies.reduce((n, r) => n + wordCount(r), 0);
      if (words > LONG_REPLY_WORDS) {
        add(4, `the reply has ${words} words; link to a Knowledge Base article for long instructions`, false);
      }
    }
    const markers = [...new Set(replies.flatMap((r) => r.match(FILL_IN_RE) || []))].sort();
    if (markers.length) {
      add(0, "the reply has fill-in markers that agents must replace before sending: " + markers.join(", "), false);
    }
    if (replies.some((r) => new RegExp(EN_US_RE.source, "i").test(r))) add(5, "a Knowledge Base link contains an en-us segment");

    const brand = brandOf(macro);
    const pattern = brand ? new RegExp(`^macro_${brand.service.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}_[a-z0-9_]+$`)
                          : /^macro_[a-z0-9]+_[a-z0-9_]+$/;
    if (!tagsOf(macro).some((t) => pattern.test(t))) {
      add(6, `no tag in the format ${brand ? `macro_${brand.service}_<macro_name>` : "macro_<service>_<macro_name>"}`);
    }
    const fields = new Set((macro.actions || []).filter((a) => a && typeof a === "object").map((a) => a.field));
    for (const [names, label] of REQUIRED) {
      if (!names.some((n) => fields.has(n))) add(7, `the macro does not set ${label}`);
    }
    return problems;
  }

  // --- new_macro.py -----------------------------------------------------------

  class InputError extends Error {}

  const escText = (s) => s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  const escAttr = (s) => escText(s).replaceAll('"', "&quot;").replaceAll("'", "&#x27;");
  let decoder = null;
  const unescape = (s) => {
    if (!s.includes("&")) return s;
    decoder = decoder || document.createElement("textarea");
    decoder.innerHTML = s.replaceAll("<", "&lt;");
    return decoder.value;
  };

  // SafeHTML of new_macro.py: keep only simple formatting and link targets. Like
  // Python's HTMLParser, it reads the tags in order and builds no tree.
  const KEEP = new Set(["p", "br", "ul", "ol", "li", "strong", "b", "em", "i", "u", "a", "code", "pre",
                        "blockquote", "h2", "h3", "h4", "hr"]);
  const VOID = new Set(["br", "hr"]);
  const DROP = new Set(["script", "style", "noscript", "nav", "header", "footer", "form", "button",
                        "svg", "iframe", "template", "head", "title"]);
  const TOKEN = /<!--[\s\S]*?(?:-->|$)|<[!?][^>]*>?|<\/([a-zA-Z][^\s/>]*)[^>]*>|<([a-zA-Z][^\s/>]*)((?:[^>"']|"[^"]*"|'[^']*')*?)(\/?)>|[^<]+|</g;
  const ATTR = /([^\s/>=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g;

  function sanitizeHtml(source) {
    const out = [];
    let dropping = 0;
    const start = (tag, attrs) => {
      if (DROP.has(tag)) { dropping++; return; }
      if (dropping || !KEEP.has(tag)) return;
      if (tag === "a") {
        const href = (attrs.get("href") || "").trim();
        out.push(/^(https?:|mailto:)/i.test(href) ? `<a href="${escAttr(href)}">` : "<a>");
        return;
      }
      out.push(`<${tag}>`);
    };
    const end = (tag) => {
      if (DROP.has(tag)) { dropping = Math.max(0, dropping - 1); return; }
      if (!dropping && KEEP.has(tag) && !VOID.has(tag)) out.push(`</${tag}>`);
    };
    TOKEN.lastIndex = 0;
    for (let m; (m = TOKEN.exec(source));) {
      const [token, endName, startName, attrText, selfClosing] = m;
      if (endName) {
        end(endName.toLowerCase());
      } else if (startName) {
        const tag = startName.toLowerCase();
        const attrs = new Map();
        for (const a of attrText.matchAll(ATTR)) {
          const value = a[2] ?? a[3] ?? a[4];
          attrs.set(a[1].toLowerCase(), value === undefined ? null : unescape(value));
        }
        start(tag, attrs);
        if (selfClosing) end(tag);
        if ((tag === "script" || tag === "style") && !selfClosing) {
          // Raw text up to the end tag, as in HTMLParser.
          const close = new RegExp(`</${tag}\\s*>`, "ig");
          close.lastIndex = TOKEN.lastIndex;
          const found = close.exec(source);
          TOKEN.lastIndex = found ? found.index : source.length;
        }
      } else if (token.startsWith("<!") || token.startsWith("<?")) {
        // A comment, doctype, or processing instruction: no text.
      } else if (!dropping) {
        out.push(escText(unescape(token)));
      }
    }
    return out.join("")
      .replace(/<a>([\s\S]*?)<\/a>/g, "$1")
      .replace(/<(p|li|h[234])>\s*<\/\1>/g, "")
      .replace(/\n\s*\n+/g, "\n")
      .trim();
  }

  const URL_RE = /https?:\/\/[^\s<>"']+[^\s<>"'.,;:!?)\]]/g;

  // Plain text to paragraphs. Blank lines separate paragraphs; URLs become links.
  function textToHtml(text) {
    const paragraphs = text.replaceAll("\r\n", "\n").split(/\n\s*\n/).map((p) => p.trim()).filter((p) => p);
    const line = (s) => {
      const pieces = [];
      let last = 0;
      for (const m of s.matchAll(URL_RE)) {
        pieces.push(escText(s.slice(last, m.index)));
        const url = escAttr(m[0]);
        pieces.push(`<a href="${url}">${url}</a>`);
        last = m.index + m[0].length;
      }
      pieces.push(escText(s.slice(last)));
      return pieces.join("");
    };
    return paragraphs.map((p) => "<p>" + p.split("\n").map(line).join("<br>") + "</p>").join("");
  }

  // The template's first paragraph when it greets the requester by name.
  function greeting(template) {
    for (const value of actionValues(template, "comment_value_html")) {
      const m = /^\s*(<p>[^<]*\{\{ticket\.requester[^<]*<\/p>)/.exec(value);
      if (m) return m[1];
    }
    return "";
  }

  // The template's actions, with the new reply and tag, in API structure.
  function buildDraft(template, brand, title, description, replyHtml, tag) {
    const own = brandOf(template);
    if (!own || own.key !== brand.key) throw new InputError(`template ${pyStr(template.id)} is not a ${brand.name} macro`);
    const actions = [];
    let hasReply = false, hasTag = false;
    for (const action of template.actions || []) {
      const field = action.field;
      if (field === "comment_value") {
        throw new InputError(`template ${pyStr(template.id)} has a plain text fallback, which this script does not fill in`);
      }
      if (field === "comment_value_html") {
        actions.push({ field, value: replyHtml });
        hasReply = true;
      } else if (TAG_FIELDS.includes(field)) {
        if (!hasTag) {
          actions.push({ field, value: tag });
          hasTag = true;
        }
      } else {
        actions.push({ ...action });
      }
    }
    if (!(hasReply && hasTag)) throw new InputError(`template ${pyStr(template.id)} must have a reply and a tag action`);
    return { title, description, active: true, actions, restriction: template.restriction ?? null };
  }

  // App.make_draft() of new_macro_app.py, without the URL source. `form` has
  // brand, name, description, tag, template, reply, format, and no_greeting.
  // Returns { errors, draft, template, problems, ready }.
  function makeDraft(form, macros, existingTitles) {
    const res = { errors: [], draft: null, template: null, problems: [], ready: false };
    const brand = BRANDS[form.brand] || null;
    const title = pySplit(form.name || "").join(" ");
    const description = (form.description || "").trim();
    for (const [ok, label] of [[brand, "the brand"], [title, "the name"], [description, "the description"]]) {
      if (!ok) res.errors.push(`Give ${label}.`);
    }
    if (!(form.reply || "").trim()) res.errors.push("Paste the reply.");
    const templateText = (form.template || "").trim();
    let templateId = null;
    if (templateText) {
      if (!/^\d+$/.test(templateText)) res.errors.push("The template must be a macro ID, for example 42980135784467.");
      else templateId = Number(templateText);
    } else if (brand) {
      templateId = brand.template_id;
      if (!templateId) res.errors.push(`${brand.name} has no team template yet. Give a template macro ID.`);
    }
    if (templateId) {
      res.template = macros.find((m) => m.id === templateId) || null;
      if (!res.template) res.errors.push(`Template ${templateId} is not in macros.json. Load a newer macros.json.`);
    }
    if (res.errors.length) return res;
    try {
      let reply = form.format === "html" ? sanitizeHtml(form.reply) : textToHtml(form.reply);
      if (!reply.trim()) throw new InputError("the source has no reply text");
      reply = stripEnUs(reply);
      if (!form.no_greeting && !reply.includes("{{ticket.requester")) reply = greeting(res.template) + reply;
      const tag = (form.tag || "").trim() || makeTag(brand, title);
      res.draft = buildDraft(res.template, brand, title, description, reply, tag);
    } catch (e) {
      if (!(e instanceof InputError)) throw e;
      res.errors.push(`${e.message.slice(0, 1).toUpperCase()}${e.message.slice(1)}.`);
      return res;
    }
    res.problems = checkMacro(res.draft, existingTitles);
    res.ready = !res.problems.some((p) => p.blocking);
    return res;
  }

  // --- the draft page of the add-on ---------------------------------------------

  // The page shows in the search page at #/draft. macro_search.html calls
  // render(api), submit(formData, api), and click(element, api); `api` gives
  // the loaded macros, the similar-macro check, the escaping of the search
  // page, and `remember`, the "Remember the files on this computer" setting.
  //
  // The page keeps the last DRAFTS_KEPT checked drafts. With `remember`, they
  // are in storage.local, and "Forget the files" removes them with the
  // macros. Without it, they are in storage.session (memory only).
  const DRAFTS_KEPT = 10;
  const EMPTY_FORM = { brand: "", name: "", description: "", tag: "", template: "", reply: "", format: "text", no_greeting: false };
  const state = { form: { ...EMPTY_FORM }, fromTextBox: false, res: null, drafts: [] };
  const storage = () => (typeof browser !== "undefined" && browser.storage && browser.storage.session ? browser.storage : null);

  async function init() {
    const store = storage();
    if (!store) return;
    // The text that "Create a macro draft from this text" keeps for this page.
    const { draftText } = await store.session.get("draftText");
    if (draftText && typeof draftText.text === "string") {
      await store.session.remove("draftText");
      state.form = { ...EMPTY_FORM, reply: draftText.text, format: draftText.format === "html" ? "html" : "text" };
      state.fromTextBox = true;
      state.res = null;
    }
    const [local, session] = await Promise.all([store.local.get("drafts"), store.session.get("drafts")]);
    state.drafts = [...(local.drafts || []), ...(session.drafts || [])]
      .filter((d) => d && d.form && typeof d.saved_at === "string")
      .sort((a, b) => (a.saved_at < b.saved_at ? 1 : -1)).slice(0, DRAFTS_KEPT);
  }

  async function saveDrafts(remember) {
    const store = storage();
    if (!store) return;
    const [keep, drop] = remember ? [store.local, store.session] : [store.session, store.local];
    await keep.set({ drafts: state.drafts });
    await drop.remove("drafts");
  }

  const titlesOf = (api) => new Set(api.macros.filter((m) => m.title).map((m) => String(m.title).toLowerCase()));

  // Check the form, and give "Fill in the copied macro draft" a ready draft.
  function check(form, api) {
    state.form = form;
    state.res = makeDraft(form, api.macros, titlesOf(api));
    const store = storage();
    if (store && state.res.ready) store.session.set({ readyDraft: forFill(state.res.draft, state.res.template.id) });
  }

  function submit(data, api) {
    const one = (key) => String(data.get(key) || "");
    check({ brand: one("brand"), name: one("name"), description: one("description"), tag: one("tag"),
            template: one("template"), reply: one("reply"), format: one("format") === "html" ? "html" : "text",
            no_greeting: data.get("no_greeting") === "1" }, api);
    state.fromTextBox = false;
    // A new check of the same name replaces the older draft.
    const name = pySplit(state.form.name).join(" ");
    const entry = { saved_at: new Date().toISOString(), title: name, form: state.form, ready: state.res.ready,
                    macro: state.res.draft, template_id: state.res.template ? state.res.template.id : null };
    state.drafts = [entry, ...state.drafts.filter((d) => !name || d.title !== name)].slice(0, DRAFTS_KEPT);
    saveDrafts(api.remember);
  }

  // The buttons of the list of recent drafts. Returns true to show the page again.
  function click(target, api) {
    const button = target.closest("button[data-draft]");
    if (!button) return false;
    const entry = state.drafts.find((d) => d.saved_at === button.dataset.draft);
    if (!entry) return false;
    if (button.dataset.action === "open") {
      check({ ...EMPTY_FORM, ...entry.form }, api);
      state.fromTextBox = false;
    } else if (button.dataset.action === "remove") {
      state.drafts = state.drafts.filter((d) => d !== entry);
      saveDrafts(api.remember);
    }
    return true;
  }

  // A paste of formatted text (issue #48). The Reply box is a plain text box, so
  // Firefox would paste only the plain text and drop the bold text, the lists,
  // and the links. The page keeps the HTML of the paste, cleaned by
  // sanitizeHtml(), and selects the HTML format. It leaves the paste alone
  // when the clipboard has no HTML, or when the Reply box has plain text that
  // the HTML would mix with.
  const MARKUP = /<(?:p|br|ul|ol|li|strong|b|em|i|a|code|pre|blockquote|h[2-4])[\s>/]/i;
  function paste(event) {
    const box = event.target;
    const data = event.clipboardData;
    const html = data ? data.getData("text/html") : "";
    if (!box || box.id !== "reply" || !box.form || !MARKUP.test(html)) return;
    const format = box.form.elements.format;
    const others = box.value.slice(0, box.selectionStart) + box.value.slice(box.selectionEnd);
    if (format.value !== "html" && others.trim()) return;
    const clean = sanitizeHtml(html).trim();
    if (!clean) return;
    event.preventDefault();
    box.setRangeText(clean, box.selectionStart, box.selectionEnd, "end");
    format.value = "html";
  }

  function forFill(draft, templateId) {
    return { template_id: templateId, title: draft.title, description: draft.description,
             reply_html: actionValues(draft, "comment_value_html").join(" "), tag: tagsOf(draft).join(" ") };
  }

  // The same file as ~/zendesk-data/drafts/ of new_macro_app.py: the body of
  // POST /api/v2/macros (issue #7), named <date>-<time>-<name>.json.
  function download(api, macro, savedAt) {
    const t = new Date(savedAt);
    const two = (n) => String(n).padStart(2, "0");
    const stamp = `${t.getFullYear()}${two(t.getMonth() + 1)}${two(t.getDate())}-${two(t.getHours())}${two(t.getMinutes())}${two(t.getSeconds())}`;
    const name = `${stamp}-${slug(macro.title).slice(0, 60)}.json`;
    const body = JSON.stringify({ macro }, null, 2) + "\n";
    return `<a class="download" download="${api.esc(name)}" href="data:application/json;charset=utf-8,` +
           `${api.esc(encodeURIComponent(body))}">Download the draft</a>`;
  }

  const STYLE = `<style>
form.draft label { display: block; font-weight: 600; margin: .8rem 0 .2rem; }
form.draft .hint { font-weight: 400; color: #555; font-size: .9rem; }
form.draft input[type=text], form.draft select, form.draft textarea { width: 100%; box-sizing: border-box; font: inherit; padding: .35rem .5rem; }
form.draft textarea[name=reply] { min-height: 12rem; }
form.draft .inline { display: inline; font-weight: 400; margin-right: 1rem; }
form.draft button { margin-top: 1rem; font-size: 1.05rem; padding: .4rem 1rem; }
.errors, .problems { border-left: 4px solid #c5221f; background: #fdecea; padding: .5rem 1rem; }
.warning { color: #8a4500; }
.ok { border-left: 4px solid #188038; background: #e6f4ea; padding: .5rem 1rem; }
.fast { border-left: 4px solid #ff1493; background: #fff0f8; padding: .5rem 1rem; }
.richreply { border: 1px solid #bbb; border-radius: .3rem; padding: .3rem .8rem; background: #fff; }
ol.steps li { margin: .4rem 0; }
ul.drafts li { margin: .3rem 0; }
ul.drafts button { font-size: .8rem; }
</style>`;

  function renderForm(api, f) {
    const { esc } = api;
    const brands = Object.values(BRANDS).map((b) =>
      `<option value="${esc(b.key)}"${f.brand === b.key ? " selected" : ""}>${esc(b.name)}` +
      (b.template_id ? "" : " (no template: give one below)") + "</option>").join("");
    const formats = [["text", "Plain text: blank lines separate paragraphs"], ["html", "HTML"]].map(([v, label]) =>
      `<label class="inline"><input type="radio" name="format" value="${v}"${f.format === v ? " checked" : ""}> ${label}</label>`).join("");
    return '<form class="draft" id="draft">' +
      '<label for="brand">Brand <span class="hint">selects the template to clone</span></label>' +
      `<select id="brand" name="brand" required><option value="">Choose a brand</option>${brands}</select>` +
      '<label for="name">Name <span class="hint">Category::Subcategory - Macro name</span></label>' +
      `<input type="text" id="name" name="name" value="${esc(f.name)}" required>` +
      '<label for="description">Description <span class="hint">when to use the macro; add an example ticket ID</span></label>' +
      `<textarea id="description" name="description" rows="3" required>${esc(f.description)}</textarea>` +
      '<label for="reply">Reply</label>' +
      `<textarea id="reply" name="reply">${esc(f.reply)}</textarea><p>${formats}</p>` +
      "<details><summary>More options</summary>" +
      '<label for="tag">Tag <span class="hint">empty: macro_&lt;service&gt;_&lt;name&gt; from the name</span></label>' +
      `<input type="text" id="tag" name="tag" value="${esc(f.tag)}">` +
      '<label for="template">Template macro ID <span class="hint">empty: the brand template</span></label>' +
      `<input type="text" id="template" name="template" value="${esc(f.template)}" inputmode="numeric">` +
      `<label class="inline"><input type="checkbox" name="no_greeting" value="1"${f.no_greeting ? " checked" : ""}> ` +
      "Do not add the greeting of the template</label></details>" +
      '<button type="submit">Check the draft</button></form>';
  }

  function renderResult(api, res) {
    const { esc } = api;
    if (res.errors.length) {
      return '<div class="errors"><h2>Fix these first</h2><ul>' + res.errors.map((e) => `<li>${esc(e)}</li>`).join("") +
        "</ul></div>";
    }
    const draft = res.draft, template = res.template, out = [];
    if (res.problems.length) {
      out.push('<div class="problems"><h2>Problems</h2><ul>' + res.problems.map((p) =>
        `<li class="${p.blocking ? "" : "warning"}">` +
        esc((p.rule ? `Rule ${p.rule}: ` : "Note: ") + p.message + (p.blocking ? "" : " (warning)")) + "</li>").join("") +
        "</ul>" + (res.ready ? "" : "<p>Fix the problems and check again.</p>") + "</div>");
    }
    const reply = actionValues(draft, "comment_value_html").join(" ");
    const similar = api.similar(`${draft.title} ${api.htmlToText(reply)}`).map((m) =>
      `<li><a href="${esc(api.adminUrl(m.id))}" target="_blank" rel="noopener noreferrer">${esc(m.title)}</a></li>`).join("");
    out.push("<h2>Similar macros</h2><p>If one of them already covers the case, stop.</p>" +
             (similar ? `<ul>${similar}</ul>` : "<p>None found.</p>"));
    out.push("<h2>Draft</h2><table>" +
      `<tr><th>Brand</th><td>${esc(brandOf(draft).name)} (template ${esc(template.id)}: ${esc(template.title)})</td></tr>` +
      `<tr><th>Available for</th><td>${esc(api.availableFor(draft))}</td></tr>` +
      `<tr><th>Tag</th><td>${esc(tagsOf(draft).join(" "))}</td></tr></table>`);
    if (res.ready) {
      const clone = `${api.base}/admin/workspaces/agent-workspace/macros/new?macro_id=${template.id}`;
      out.push('<p class="ok">The draft is ready. The add-on keeps it until you close Firefox.</p>' +
        '<h2>Create it in Admin Center</h2><ol class="steps">' +
        `<li><a href="${esc(clone)}" target="_blank" rel="noopener noreferrer">Open the clone of the template</a>. ` +
        "Nothing is created until you click Create.</li>" +
        "<li>In the clone form, press Command+Shift+M (Alt+Shift+M on Windows and Linux), or right-click the form " +
        "and choose Fill in the copied macro draft. The add-on fills in the name, the description, the reply, and the tag.</li>" +
        "<li>Read the form, and click Create. Then apply the macro to a new test ticket, make sure that all actions " +
        "work, delete the test ticket, ask for a review, and download the macros again.</li></ol>" +
        `<p>${download(api, draft, (state.drafts[0] && state.drafts[0].macro === draft ? state.drafts[0].saved_at : new Date().toISOString()))} ` +
        "(the body of POST /api/v2/macros)</p>" +
        `<h3>Reply</h3><div class="richreply">${sanitizeHtml(reply)}</div>`);
    } else {
      out.push(`<h3>Reply</h3><div class="reply">${api.linked(api.htmlToText(reply))}</div>`);
    }
    out.push('<details><summary>API JSON</summary><pre class="json">' +
             esc(JSON.stringify({ macro: draft }, null, 2)) + "</pre></details>");
    return out.join("");
  }

  function renderDrafts(api) {
    if (!state.drafts.length) return "";
    const { esc } = api;
    const where = api.remember ? "on this computer, until you click Forget the files" : "until you close Firefox";
    return `<h2>Recent drafts</h2><p class="meta">The add-on keeps the last ${DRAFTS_KEPT} drafts ${where}.</p><ul class="drafts">` +
      state.drafts.map((d) => `<li>${esc(d.title || "(no name)")} <span class="meta">${esc(d.saved_at.slice(0, 16).replace("T", " "))} UTC · ` +
        `${d.ready ? "ready" : "not ready"}</span> ` +
        `<button type="button" data-draft="${esc(d.saved_at)}" data-action="open">Open</button> ` +
        `<button type="button" data-draft="${esc(d.saved_at)}" data-action="remove">Remove</button>` +
        (d.ready && d.macro ? ` ${download(api, d.macro, d.saved_at)}` : "") + "</li>").join("") + "</ul>";
  }

  function render(api) {
    return STYLE + '<p><a href="#/">Back to search</a></p><h1>New Zendesk macro</h1>' +
      `<p class="count">${api.esc(api.count)}. The add-on never creates a macro.</p>` +
      (state.fromTextBox ? '<p class="fast">The text of the text box is in the Reply box. Fill in the brand, ' +
                           "the name, and the description, and click Check the draft.</p>" : "") +
      renderForm(api, state.form) + (state.res ? renderResult(api, state.res) : "") + renderDrafts(api);
  }

  window.macroDraft = Object.freeze({
    BRANDS, actionValues, tagsOf, brandOf, stripEnUs, slug, makeTag, wordCount, pyRepr, checkMacro,
    sanitizeHtml, textToHtml, greeting, buildDraft, makeDraft, forFill,
    page: Object.freeze({ init, submit, click, paste, render }),
  });
})();
