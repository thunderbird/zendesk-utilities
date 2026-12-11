# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Copy macros.json and groups.json into a shared Google Drive folder.

The folder must already exist and must be shared by hand with the team. The
files never go into this repository or into a folder that iCloud syncs.

    uv run share_macros.py --dest "~/Google Drive/My Drive/Macro search"
"""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from scrape_macros import (
    DEFAULT_GROUPS_OUT,
    DEFAULT_OUT,
    ScrapeError,
    synced_locations,
    unsafe_location,
)

DEST_ENV = "MACRO_SHARE_DIR"
FILES = ("macros.json", "groups.json")


def sources(macros_dir: Path, groups_dir: Path) -> list[Path]:
    return [macros_dir / FILES[0], groups_dir / FILES[1]]


def check_dest(dest: Path, locations: list[Path] | None = None) -> Path:
    """Return the resolved folder, or raise if it is missing or in a synced place."""
    dest = dest.expanduser()
    bad = unsafe_location(dest, synced_locations() if locations is None else locations)
    if bad:
        raise ScrapeError(f"{dest} is inside {bad}, where macros must not go")
    if not dest.is_dir():
        raise ScrapeError(f"{dest} is not a folder (this script does not create it)")
    return dest.resolve()


def check_source(path: Path) -> None:
    if not path.is_file():
        raise ScrapeError(f"{path} is missing. Run scrape_macros.py first")
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except ValueError as err:
        raise ScrapeError(f"{path} is not valid JSON: {err}") from None


def copy_atomic(src: Path, dest_dir: Path) -> Path:
    """Copy through a temporary name, so a reader never sees half a file."""
    target = dest_dir / src.name
    tmp = dest_dir / (src.name + ".tmp")
    shutil.copyfile(src, tmp)
    os.replace(tmp, target)
    return target


def share(macros_dir: Path, groups_dir: Path, dest: Path,
          locations: list[Path] | None = None) -> list[Path]:
    dest = check_dest(dest, locations)
    paths = sources(macros_dir, groups_dir)
    for p in paths:
        check_source(p)
    return [copy_atomic(p, dest) for p in paths]


def parse_args(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dest", type=Path,
                    default=Path(os.environ[DEST_ENV]) if os.environ.get(DEST_ENV) else None,
                    help=f"existing shared folder (or set {DEST_ENV})")
    ap.add_argument("--macros", type=Path, default=DEFAULT_OUT,
                    help="folder with macros.json (default: %(default)s)")
    ap.add_argument("--groups", type=Path, default=DEFAULT_GROUPS_OUT,
                    help="folder with groups.json (default: %(default)s)")
    args = ap.parse_args(argv)
    if args.dest is None:
        ap.error(f"give --dest or set {DEST_ENV}")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        for target in share(args.macros.expanduser(), args.groups.expanduser(), args.dest):
            print(f"Copied to {target}")
    except ScrapeError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
