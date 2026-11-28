#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
#
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Build the Firefox add-on of the macro search app (issue #21).

  uv run build_firefox_addon.py            # ~/zendesk-addon/firefox-addon/ and the .xpi file
  uv run build_firefox_addon.py --out DIR

The default folder is outside ~/Documents. macOS can stop Firefox from
reading the files of an add-on in ~/Documents: the toolbar button then
shows, but the search page stays empty.

The add-on reuses macro_search.html. An add-on page cannot run an inline
script, so this script moves the inline script into search.js, and
search.html loads firefox_addon/host.js first. Do not edit the output.
The add-on is unsigned, so Firefox release loads it only as a temporary
add-on in about:debugging.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HTML = HERE / "macro_search.html"
DEFAULT_OUT = Path.home() / "zendesk-addon" / "firefox-addon"
SOURCE_DIR = HERE / "firefox_addon"
STATIC_FILES = ("manifest.json", "apply_macro.js", "fill_draft.js", "draft_text.js", "insert_text.js", "macro_draft.js", "background.js", "host.js", "icon.svg")
# The draft rules and the host first, then the script of macro_search.html.
PAGE_SCRIPTS = '<script src="macro_draft.js"></script><script src="host.js"></script><script src="search.js"></script>'
SCRIPT = re.compile(r"<script>(.*?)</script>", re.S)
CSP_HASH = re.compile(r"script-src 'sha256-[A-Za-z0-9+/=]+'")


def addon_files(html: str) -> dict[str, str]:
    """search.html and search.js from the text of macro_search.html."""
    scripts = SCRIPT.findall(html)
    if len(scripts) != 1 or len(CSP_HASH.findall(html)) != 1:
        raise ValueError("macro_search.html must have one inline script and one script-src hash")
    page = SCRIPT.sub(lambda _: PAGE_SCRIPTS, html)
    page = CSP_HASH.sub("script-src 'self'", page)
    page = page.replace("<!doctype html>\n", "<!doctype html>\n<!-- Made by build_firefox_addon.py "
                        "from macro_search.html. Do not edit. -->\n", 1)
    return {"search.html": page, "search.js": scripts[0]}


def build(out: Path) -> Path:
    """Write the add-on files into `out`, and the .xpi file next to it."""
    manifest = json.loads((SOURCE_DIR / "manifest.json").read_text(encoding="utf-8"))
    if out.exists():
        # Delete only an earlier build, never another folder.
        if any(out.iterdir()) and not (out / "manifest.json").is_file():
            raise ValueError(f"{out} is not empty and is not an add-on build")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in STATIC_FILES:
        shutil.copyfile(SOURCE_DIR / name, out / name)
    for name, text in addon_files(HTML.read_text(encoding="utf-8")).items():
        (out / name).write_text(text, encoding="utf-8")
    xpi = out.parent / f"zendesk-macro-search-{manifest['version']}.xpi"
    # A new file, not a rewrite: Firefox can have the old .xpi file open, and
    # a rewrite in place gives it broken files.
    tmp = xpi.with_suffix(".xpi.tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(out.iterdir()):
            z.write(path, path.name)
    tmp.replace(xpi)
    return xpi


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the Firefox add-on of the macro search app.")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT,
                    help="output directory (default: %(default)s)")
    args = ap.parse_args(argv)
    try:
        xpi = build(args.out.expanduser())
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Add-on directory: {args.out}\nUnsigned add-on: {xpi}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
