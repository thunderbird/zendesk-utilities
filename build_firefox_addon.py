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

  uv run build_firefox_addon.py            # ~/zendesk-addon/firefox-addon-new/ and the .xpi file
  uv run build_firefox_addon.py --out DIR

The default folder is outside ~/Documents. macOS can stop Firefox from
reading the files of an add-on in ~/Documents: the toolbar button then
shows, but the search page stays empty.

The add-on reuses macro_search.html. An add-on page cannot run an inline
script, so this script moves the inline script into search.js, and
search.html loads firefox_addon/host.js first. Do not edit the output.

The build writes the git commit into search.html, and the search page shows
it with the add-on version, for example "Add-on 1.5.0, build da74c2d"
(issue #30). "+changes" marks a build from add-on files with changes that are
not committed. githooks/ rebuilds the default folder after git changes main.
The add-on is unsigned, so Firefox release loads it only as a temporary
add-on in about:debugging.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HTML = HERE / "macro_search.html"
DEFAULT_OUT = Path.home() / "zendesk-addon" / "firefox-addon-new"
SOURCE_DIR = HERE / "firefox_addon"
STATIC_FILES = ("manifest.json", "apply_macro.js", "fill_draft.js", "draft_text.js", "insert_text.js", "macro_draft.js", "background.js", "host.js", "icon.svg")
# The draft rules and the host first, then the script of macro_search.html.
PAGE_SCRIPTS = '<script src="macro_draft.js"></script><script src="host.js"></script><script src="search.js"></script>'
SCRIPT = re.compile(r"<script>(.*?)</script>", re.S)
CSP_HASH = re.compile(r"script-src 'sha256-[A-Za-z0-9+/=]+'")
# The files of the add-on. A change in one of them gives "+changes".
ADDON_SOURCES = ("macro_search.html", "firefox_addon", "build_firefox_addon.py")
BUILD_META = '<meta name="macro-search-build" content="{}">'


def build_label() -> str:
    """The short git commit, with "+changes" for add-on files that are not committed.

    "" outside a git checkout, for example in a `git archive` copy.
    """
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(HERE), *args], capture_output=True, text=True,
                              check=True, timeout=10).stdout.strip()
    try:
        commit = git("rev-parse", "--short", "HEAD")
        changed = git("status", "--porcelain", "--", *ADDON_SOURCES)
    except (OSError, subprocess.SubprocessError):
        return ""
    return commit + ("+changes" if changed else "") if re.fullmatch(r"[0-9a-f]{4,40}", commit) else ""


def addon_files(html: str, label: str = "") -> dict[str, str]:
    """search.html and search.js from the text of macro_search.html."""
    scripts = SCRIPT.findall(html)
    if len(scripts) != 1 or len(CSP_HASH.findall(html)) != 1:
        raise ValueError("macro_search.html must have one inline script and one script-src hash")
    page = SCRIPT.sub(lambda _: PAGE_SCRIPTS, html)
    page = CSP_HASH.sub("script-src 'self'", page)
    page = page.replace("<!doctype html>\n", "<!doctype html>\n<!-- Made by build_firefox_addon.py "
                        "from macro_search.html. Do not edit. -->\n", 1)
    if label:
        page = page.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + BUILD_META.format(label), 1)
    return {"search.html": page, "search.js": scripts[0]}


def build(out: Path, label: str | None = None) -> Path:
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
    label = build_label() if label is None else label
    for name, text in addon_files(HTML.read_text(encoding="utf-8"), label).items():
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
