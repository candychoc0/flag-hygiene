"""Unit tests (no Flagsmith needed). Run with:  python3 -m unittest discover tests"""

import unittest
from datetime import datetime, timedelta, timezone

from flag_hygiene.analyzer import analyze, health_score
from flag_hygiene.flagsmith import Feature
from flag_hygiene.scanner import Reference, scan_text

NOW = datetime(2026, 11, 29, tzinfo=timezone.utc)


def feat(name, states, age_days=1, changed_days=1, tags=(), archived=False, segments=0):
    return Feature(
        id=hash(name), name=name, created_date=NOW - timedelta(days=age_days), is_archived=archived,
        tag_ids=list(tags), states=states, last_changed=NOW - timedelta(days=changed_days),
        num_segment_overrides=segments,
    )


class ScannerTests(unittest.TestCase):
    def test_python_and_js_calls(self):
        code = (
            'if flags.is_feature_enabled("new_checkout"):\n'
            "    x = flags.get_feature_value('banner_text')\n"
            "flagsmith.hasFeature(`dark_mode`)\n"
            'const { a, b } = useFlags(["flag_a", "flag-b"])\n'
            '# just a string "not_a_flag"\n'
        )
        names = [n for n, _ in scan_text(code)]
        self.assertEqual(names, ["new_checkout", "banner_text", "dark_mode", "flag_a", "flag-b"])

    def test_line_numbers(self):
        self.assertEqual(scan_text('\n\nhasFeature("x")'), [("x", 3)])


class AnalyzerTests(unittest.TestCase):
    def kinds(self, refs, features, **kw):
        return {(f.kind, f.flag) for f in analyze(refs, features, now=NOW, **kw)}

    def test_all_kinds(self):
        r = [Reference("a.py", 1)]
        refs = {"missing_one": r, "rolled": r, "off_old": r, "stale_one": r}
        features = [
            feat("rolled", {"Dev": True, "Prod": True}),
            feat("unused_one", {"Dev": True, "Prod": False}),
            feat("off_old", {"Dev": False, "Prod": False}, age_days=90),
            feat("stale_one", {"Dev": True, "Prod": False}, changed_days=60),
        ]
        self.assertEqual(
            self.kinds(refs, features),
            {("missing", "missing_one"), ("rolled_out", "rolled"), ("unused", "unused_one"),
             ("never_on", "off_old"), ("stale", "stale_one")},
        )

    def test_permanent_tag_and_ignore_are_skipped(self):
        features = [feat("kill_switch", {"Prod": True}, tags=[7]), feat("other", {"Prod": True})]
        self.assertEqual(self.kinds({}, features, permanent_tag_ids={7}, ignore={"other"}), set())

    def test_segment_overrides_mean_not_fully_rolled_out(self):
        features = [feat("partial", {"Prod": True}, segments=2)]
        self.assertNotIn(("rolled_out", "partial"), self.kinds({"partial": [Reference("a", 1)]}, features))

    def test_archived_flag_used_in_code_is_missing(self):
        features = [feat("old", {"Prod": True}, archived=True)]
        self.assertEqual(self.kinds({"old": [Reference("a", 1)]}, features), {("missing", "old")})

    def test_new_flag_off_everywhere_is_fine(self):
        self.assertEqual(self.kinds({"new": [Reference("a", 1)]}, [feat("new", {"Prod": False})]), set())

    def test_score(self):
        self.assertEqual(health_score([], 0), 100)


if __name__ == "__main__":
    unittest.main()
