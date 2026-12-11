import tempfile
import unittest
from pathlib import Path

import share_macros
from scrape_macros import ScrapeError


class Share(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name).resolve()
        self.macros, self.groups, self.dest = root / "m", root / "g", root / "drive"
        for d in (self.macros, self.groups, self.dest):
            d.mkdir()
        (self.macros / "macros.json").write_text('{"macros": []}')
        (self.groups / "groups.json").write_text('{"groups": []}')

    def test_copies_both_files(self):
        out = share_macros.share(self.macros, self.groups, self.dest, locations=[])
        self.assertEqual([p.name for p in out], ["macros.json", "groups.json"])
        self.assertEqual((self.dest / "groups.json").read_text(), '{"groups": []}')
        self.assertFalse(list(self.dest.glob("*.tmp")))

    def test_refuses_synced_folder(self):
        with self.assertRaises(ScrapeError):
            share_macros.share(self.macros, self.groups, self.dest,
                               locations=[self.dest.parent])

    def test_does_not_create_the_folder(self):
        with self.assertRaises(ScrapeError):
            share_macros.share(self.macros, self.groups, self.dest / "typo", locations=[])
        self.assertFalse((self.dest / "typo").exists())

    def test_bad_json_copies_nothing(self):
        (self.groups / "groups.json").write_text("{oops")
        with self.assertRaises(ScrapeError):
            share_macros.share(self.macros, self.groups, self.dest, locations=[])
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_missing_source(self):
        (self.macros / "macros.json").unlink()
        with self.assertRaises(ScrapeError):
            share_macros.share(self.macros, self.groups, self.dest, locations=[])


if __name__ == "__main__":
    unittest.main()
