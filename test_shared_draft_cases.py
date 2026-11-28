# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Run test_cases/draft.json against the Python draft rules (issue #25).

test_firefox_addon.py runs the same cases against the JavaScript rules of the
Firefox add-on, so the two must give the same results. The macros are made up.
"""

import json
import tempfile
import unittest
from pathlib import Path

import macro_rules as rules
import new_macro as nm
import new_macro_app as app

CASES = json.loads((Path(__file__).parent / "test_cases" / "draft.json").read_text(encoding="utf-8"))


def problems(ps):
    return [{"rule": p.rule, "message": p.message, "blocking": p.blocking} for p in ps]


class SharedDraftCases(unittest.TestCase):
    def test_small_rules(self):
        for c in CASES["slug"]:
            self.assertEqual(rules.slug(c["text"]), c["slug"])
        for c in CASES["make_tag"]:
            self.assertEqual(rules.make_tag(rules.BRANDS[c["brand"]], c["name"]), c["tag"])
        for c in CASES["strip_en_us"]:
            self.assertEqual(rules.strip_en_us(c["html"]), c["result"])
        for c in CASES["word_count"]:
            self.assertEqual(rules.word_count(c["html"]), c["count"])
        for c in CASES["repr"]:
            self.assertEqual(repr(c["text"]), c["repr"])

    def test_reply_sources(self):
        for c in CASES["text_to_html"]:
            self.assertEqual(nm.text_to_html(c["text"]), c["html"])
        for c in CASES["sanitize_html"]:
            with self.subTest(c["html"]):
                self.assertEqual(nm.sanitize_html(c["html"]), c["result"])
        for c in CASES["greeting"]:
            self.assertEqual(nm.greeting(c["template"]), c["greeting"])

    def test_check_macro(self):
        for c in CASES["check_macro"]:
            with self.subTest(c["label"]):
                self.assertEqual(problems(rules.check_macro(c["macro"], set(c["titles"]))), c["problems"])

    def test_make_draft(self):
        with tempfile.TemporaryDirectory() as tmp:
            application = app.App(CASES["macros"], [{"id": 1, "name": "Tier 1"}], Path(tmp) / "drafts")
            for c in CASES["make_draft"]:
                with self.subTest(c["label"]):
                    params = {k: ["1" if v is True else "" if v is False else v] for k, v in c["form"].items()}
                    res = application.make_draft(app.Form.parse(params))
                    self.assertEqual(res.errors, c["errors"])
                    self.assertEqual(res.draft, c["draft"])
                    self.assertEqual(problems(res.problems), c["problems"])
                    self.assertEqual(res.ready, c["ready"])


if __name__ == "__main__":
    unittest.main()
