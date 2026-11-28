# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
#
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Write test_cases/draft.json from made-up macros and the Python draft rules.

  uv run test_cases/generate_draft.py

The JavaScript rules of the Firefox add-on (firefox_addon/macro_draft.js,
issue #25) must give the same results: test_shared_draft_cases.py runs the
cases against Python, and test_firefox_addon.py runs them in Firefox. Run
this script after an intended change to a rule, read the printed summary
and `git diff test_cases/draft.json`, and then change the JavaScript rules.
Never regenerate only to make a failing test pass.

The cases leave out two messages that differ on purpose: a missing reply
("Give a URL or paste the reply." has no URL field in the add-on) and a
template that is not in macros.json (the add-on cannot run Python).
"""
import json
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import macro_rules as rules  # noqa: E402
import new_macro as nm  # noqa: E402
import new_macro_app as app  # noqa: E402

TM, TFA = rules.BRANDS["thundermail"], rules.BRANDS["tfa"]


def template(i, brand, reply="<p>Hello {{ticket.requester.first_name}},</p><p>&nbsp;</p>", extra=()):
    return {"id": i, "title": f"{brand.name}::Category::Subcategory::New macro template",
            "description": "Clone me", "active": True,
            "restriction": {"type": "Group", "id": 1, "ids": [1, 2]},
            "actions": [
                {"field": "brand_id", "value": str(brand.brand_id)},
                {"field": "custom_status_id", "value": "33974533354003"},
                {"field": "comment_mode_is_public", "value": "true"},
                {"field": "comment_value_html", "value": reply},
                {"field": "current_tags", "value": "macro_x_template"},
                {"field": "group_id", "value": "current_groups"},
                {"field": "assignee_id", "value": "current_user"},
                *extra]}


macros = [
    template(TM.template_id, TM),
    template(TFA.template_id, TFA, reply="<p>Hi there,</p>"),
    template(900, TM, extra=[{"field": "comment_value", "value": "plain fallback"}]),
    {**template(901, TM), "actions": [a for a in template(901, TM)["actions"] if a["field"] != "current_tags"]},
    {**template(902, TM), "title": "Thundermail::Accounts - Existing macro"},
]

slugs = ["Thundermail::Appointment - Adding calendars", "  A  b--C  ", "Café über ß", "___", "x"]
tag_names = [("thundermail", "Thundermail::Appointment - Adding calendars"), ("tfa", "No separator"),
             ("donors", "Donors::A::B - C d")]
en_us = ['<a href="https://support.tb.pro/hc/en-us/articles/1">x</a>', "support.mozilla.org/en-US/kb/x and /hc/EN-US/",
         "/hc/en-us-x/ and /hc/en-us"]
words = ["<p>one two</p><p>three</p>", "a b\tc\nd", "", "<b>bold</b>text"]
reprs = ["plain", "it's", "both ' and \"", "back\\slash", "tab\tnew\nline", "nul\x00 and   and 　 and é"]
texts = ["One paragraph.", "First line\nsecond line\n\nNew paragraph.\r\n\r\nThird.",
         "See https://support.tb.pro/hc/en-us/articles/1-imap, then reply.",
         "Links: (https://a.example/x?y=1&z=2) and https://b.example/end.", "<b>not html</b> & \"quotes\" 'single'",
         "   \n\n  ", "Fill [[COUNTRY]] and {{ticket.requester.first_name}}"]
htmls = ["<p>Hi&nbsp;<b>there</b></p><p>Bye</p><script>x()</script>",
         "<P CLASS=a>Upper <STRONG>case</STRONG></P>",
         '<p>Go <a href="https://example.org/a?b=1&amp;c=2" target="_blank" onclick="x()">here</a></p>',
         '<a href="javascript:alert(1)">run</a> <a href="mailto:a@example.org">mail</a> <a href="/relative">rel</a> <a>none</a>',
         "<div><span>Inner</span> text</div><br/><hr>",
         "<style>p{color:red}</style><p>Styled</p><!-- comment --><noscript><p>hidden</p></noscript>",
         "<ul><li>one</li><li></li><li>two</li></ul><p> </p><h2>Title</h2><h5>small</h5>",
         "<nav><a href='https://x.example'>menu</a></nav><p>A &lt;tag&gt; &amp; &quot;q&quot; &#x27;s&#39;</p>",
         "<p>a</p>\n\n\n<p>b</p>\n", "<table><tr><td>cell</td></tr></table>", "<script>if (a < b) { x('</p>') }</script><p>after</p>",
         "plain text with & and <3", "<p>Line<br>break</p><pre>code  spaced</pre><blockquote>q</blockquote>",
         '<a href=" https://spaces.example ">trimmed</a>', "<p>€ &euro; &copy &unknown; &#8364;</p>"]
greetings = [macros[0], macros[1], template(5, TM, reply="  <p>Dear {{ticket.requester.name}}!</p><p>x</p>"),
             template(6, TM, reply="<p><b>Hello</b> {{ticket.requester.first_name}}</p>")]


def draft(**kw):
    args = dict(title="Thundermail::Accounts - POP3 support", description="Use for POP3 questions",
                reply_html="<p>We do not support POP3.</p>", tag="macro_thundermail_accounts_pop3_support")
    args.update(kw)
    return nm.build_draft(macros[0], TM, **args)


long_reply = "<p>" + " ".join(f"word{i}" for i in range(260)) + "</p>"
checks = [
    ("good", draft(), set()),
    ("existing title", draft(title="Thundermail::Accounts - Existing macro"), {"thundermail::accounts - existing macro"}),
    ("bad name", draft(title="No category name"), set()),
    ("quote in name", draft(title="Bad 'name'"), set()),
    ("empty description", draft(description="  "), set()),
    ("no reply", draft(reply_html="  "), set()),
    ("long reply", draft(reply_html=long_reply), set()),
    ("markers", draft(reply_html="<p>[[COUNTRY]] then [[AMOUNT]] and [[COUNTRY]]</p>"), set()),
    ("en-us link", draft(reply_html='<a href="https://support.tb.pro/hc/en-us/articles/1">kb</a>'), set()),
    ("wrong tag", draft(tag="macro_donors_x"), set()),
    ("no tag", draft(tag="plain"), set()),
    ("missing actions", {"title": "A::B - C", "description": "d", "actions": [
        {"field": "comment_value", "value": "Reply"}, {"field": "set_tags", "value": "macro_any_tag other"}]}, set()),
    ("status instead of custom status", {**draft(), "actions": [
        {"field": "status", "value": "solved"} if a["field"] == "custom_status_id" else a for a in draft()["actions"]]}, set()),
    ("no brand", {"title": "A::B - C", "description": "d", "actions": [{"field": "current_tags", "value": "macro_x_y"}]}, set()),
]

GOOD = {"brand": "thundermail", "name": "Thundermail::Accounts - IMAP support",
        "description": "Use for IMAP questions. Example: #1234", "tag": "", "template": "",
        "reply": "We support IMAP.\n\nSee https://support.tb.pro/hc/en-us/articles/1-imap", "format": "text",
        "no_greeting": False}
forms = [
    ("good text", {}),
    ("good html", {"reply": '<p>We <b>support</b> IMAP. <a href="https://support.tb.pro/hc/en-us/articles/1">Read</a>.</p>',
                   "format": "html"}),
    ("own greeting", {"reply": "Hi {{ticket.requester.first_name}},\n\nYes."}),
    ("no greeting", {"no_greeting": True}),
    ("own tag", {"tag": "macro_thundermail_custom"}),
    ("spaces in name", {"name": "  Thundermail::Accounts   -  IMAP  ", "description": "  Use it.  "}),
    ("bad name", {"name": "IMAP support"}),
    ("missing fields", {"brand": "", "name": " ", "description": ""}),
    ("brand without template", {"brand": "donors"}),
    ("template not a number", {"template": "abc"}),
    ("other template", {"brand": "tfa"}),
    ("template of another brand", {"brand": "tfa", "template": str(TM.template_id)}),
    ("plain text fallback", {"template": "900"}),
    ("template without tag", {"template": "901"}),
    ("empty html", {"reply": "<script>x()</script>", "format": "html"}),
    ("existing title", {"name": "Thundermail::Accounts - Existing macro"}),
]


def problems(ps):
    return [{"rule": p.rule, "message": p.message, "blocking": p.blocking} for p in ps]


with tempfile.TemporaryDirectory() as tmp:
    application = app.App(macros, [{"id": 1, "name": "Tier 1"}], pathlib.Path(tmp) / "drafts")
    form_cases = []
    for label, change in forms:
        values = {**GOOD, **change}
        res = application.make_draft(app.Form.parse(
            {k: ["1" if v is True else "" if v is False else v] for k, v in values.items()}))
        form_cases.append({"label": label, "form": values, "errors": res.errors, "draft": res.draft,
                           "template_id": res.template["id"] if res.template else None,
                           "problems": problems(res.problems), "ready": res.ready})

doc = {
    "comment": "Shared test cases for the Python and JavaScript macro draft rules (issue #25). The macros are made up. "
               "Regenerate the expected values only after you check that a change is intended.",
    "macros": macros,
    "slug": [{"text": t, "slug": rules.slug(t)} for t in slugs],
    "make_tag": [{"brand": b, "name": n, "tag": rules.make_tag(rules.BRANDS[b], n)} for b, n in tag_names],
    "strip_en_us": [{"html": h, "result": rules.strip_en_us(h)} for h in en_us],
    "word_count": [{"html": h, "count": rules.word_count(h)} for h in words],
    "repr": [{"text": t, "repr": repr(t)} for t in reprs],
    "text_to_html": [{"text": t, "html": nm.text_to_html(t)} for t in texts],
    "sanitize_html": [{"html": h, "result": nm.sanitize_html(h)} for h in htmls],
    "greeting": [{"template": t, "greeting": nm.greeting(t)} for t in greetings],
    "check_macro": [{"label": label, "macro": m, "titles": sorted(titles), "problems": problems(rules.check_macro(m, titles))}
                    for label, m, titles in checks],
    "make_draft": form_cases,
}
out = REPO / "test_cases" / "draft.json"
out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
for c in doc["sanitize_html"]:
    print("sanitize:", repr(c["html"][:50]), "->", repr(c["result"]))
for c in form_cases:
    print("make_draft:", c["label"], "->", c["errors"] or [p["message"] for p in c["problems"]] or "ready")
