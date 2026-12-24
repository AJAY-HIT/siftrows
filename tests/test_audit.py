import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from siftrows import analyze
from siftrows.cli import main


def flags(report):
    return {f["check"] for f in report.findings}


class AuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.file = self.folder / "input.csv"
        self.file.write_text("id,x,y\n001,2,yes\n002, ,no\n002, ,no\n", encoding="utf-8")

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return main([str(self.file), *map(str, args)])

    def test_duplicates_and_blanks(self):
        report = analyze(self.file)
        self.assertEqual(report.data["duplicates"], 1)
        self.assertEqual(report.data["missing"], 2)
        self.assertEqual(report.score, 51.85)

    def test_identifiers_preserve_leading_zeroes(self):
        self.file.write_text("code,flag\n001,NA\n1,NA\n")
        report = analyze(self.file)
        self.assertEqual(report.score, 100)
        self.assertEqual(report.data["columns"][0]["distinct"], 2)

    def test_bom_and_quoted_cells(self):
        self.file.write_text('\ufeffcode,label\nA,"one,two"\nB,"multi\nline"\n', encoding="utf-8")
        self.assertEqual(analyze(self.file, target="label").data["rows"], 2)

    def test_bad_inputs(self):
        for value in ["", "a,b\n", "a, a\n1,2", "a, \n1,2", "a,b\n1", 'a,b\n"oops,2']:
            with self.subTest(value=value):
                self.file.write_text(value)
                with self.assertRaises(ValueError):
                    analyze(self.file)

    def test_target_and_threshold_validation(self):
        for kwargs in [dict(target="none"), dict(imbalance=0.2), dict(correlation=0)]:
            with self.assertRaises(ValueError):
                analyze(self.file, **kwargs)

    def test_input_not_modified(self):
        df = pd.DataFrame({"a": [1, 2, None], "b": ["hello", " ", "NA"]})
        before = df.copy()
        self.assertEqual(analyze(df).data["missing"], 2)
        pd.testing.assert_frame_equal(before, df)

    def test_empty_and_constant_columns(self):
        report = analyze(pd.DataFrame({"a":[None,None], "b":[1,1]}),target="a")
        self.assertTrue({"Constant", "Empty target"} <= flags(report))

    def test_short_sample_no_correlation_or_iqr(self):
        r = analyze(pd.DataFrame({"a":[1,2], "b":[1,2]}))
        self.assertFalse(r.findings)

    def test_mixed_and_infinite(self):
        r = analyze(pd.DataFrame({"x":["2","inf","oops"]}))
        self.assertTrue({"Non-finite","Mixed values"} <= flags(r))

    def test_iqr(self):
        r = analyze(pd.DataFrame({"value":[1,2,3,4,99]}))
        self.assertEqual(r.data["columns"][0]["outliers"],1)

    def test_duplicates_do_not_imply_leakage(self):
        r = analyze(pd.DataFrame({"a":[1,1,1], "b":[1,1,1]}),target="b")
        self.assertIn("Single class",flags(r))
        self.assertNotIn("Target copy",flags(r))

    def test_target_copy(self):
        df = pd.DataFrame({"status":["yes","no",None],"y":["yes","no",None]})
        self.assertIn("Target copy",flags(analyze(df,target="y")))

    def test_negative_correlation(self):
        df = pd.DataFrame({"x":[1,2,3,4],"y":[8,6,4,2]})
        self.assertIn("Possible leakage",flags(analyze(df,target="y")))
        self.assertIn("Correlated pair",flags(analyze(df)))

    def test_imbalance_inclusive(self):
        r = analyze(pd.DataFrame({"y":["a"]*9+["b",None]}),target="y")
        self.assertIn("Class imbalance",flags(r))

    def test_exports_and_html_escaping(self):
        df = pd.DataFrame({"<script>":["hidden-value","hidden-value"]})
        report = analyze(df)
        h, j, p = [self.folder / ("report."+suffix) for suffix in ("html","json","pdf")]
        report.export_html(h)
        report.export_json(j)
        report.export_pdf(p)
        self.assertTrue(p.read_bytes().startswith(b"%PDF-"))
        self.assertEqual(json.loads(j.read_text()),report.data)
        html = h.read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;",html)
        self.assertNotIn("<script>",html)
        for path in (h,j):
            self.assertNotIn("hidden-value",path.read_text(encoding="utf-8"))

    def test_cli(self):
        p = self.folder / "report.json"
        self.assertEqual(self.cli("--fail-on-findings","-o",p),1)
        self.assertTrue(p.exists())
        self.assertEqual(self.cli("-o",p),2)
        self.assertEqual(self.cli("-o",p,"--force"),0)
        self.assertEqual(self.cli("-o","result.dat"),2)

    def test_input_cannot_be_an_output(self):
        self.file = self.file.rename(self.folder / "input.json")
        data = self.file.read_bytes()
        self.assertEqual(self.cli("-o",self.file,"--force"),2)
        self.assertEqual(self.file.read_bytes(),data)

    def hardlink(self, path, target):
        try:
            path.hardlink_to(target)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Hard links unavailable: {exc}")

    def test_force_rejects_hardlinked_output_before_writing(self):
        original = self.folder / "keep.txt"
        original.write_bytes(b"keep this file")
        alias = self.folder / "report.json"
        self.hardlink(alias, original)
        earlier = self.folder / "report.html"
        earlier.write_bytes(b"keep the earlier report too")
        self.assertEqual(self.cli("--force", "-o", earlier, "-o", alias), 2)
        self.assertEqual(original.read_bytes(), b"keep this file")
        self.assertEqual(alias.read_bytes(), b"keep this file")
        self.assertEqual(earlier.read_bytes(), b"keep the earlier report too")

    def test_force_rejects_two_hardlinked_report_paths(self):
        json_path = self.folder / "report.json"
        json_path.write_bytes(b"original report")
        html_path = self.folder / "report.html"
        self.hardlink(html_path, json_path)
        self.assertEqual(self.cli("--force", "-o", json_path, "-o", html_path), 2)
        self.assertEqual(json_path.read_bytes(), b"original report")
        self.assertEqual(html_path.read_bytes(), b"original report")

    def test_force_rejects_hardlink_to_input(self):
        alias = self.folder / "report.json"
        self.hardlink(alias, self.file)
        before = self.file.read_bytes()
        self.assertEqual(self.cli("--force", "-o", alias), 2)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(alias.read_bytes(), before)

    def test_force_replaces_independent_report_files(self):
        json_path = self.folder / "report.json"
        html_path = self.folder / "report.html"
        for path in (json_path, html_path):
            path.write_bytes(b"original report")
        self.assertEqual(self.cli("--force", "-o", json_path, "-o", html_path), 0)
        self.assertEqual(json.loads(json_path.read_text())["rows"], 3)
        self.assertTrue(html_path.read_text().startswith("<!doctype html>"))

    def test_invalid_report_destination_preserves_earlier_report(self):
        earlier = self.folder / "report.json"
        directory = self.folder / "directory.html"
        directory.mkdir()
        file_parent = self.folder / "not-a-directory"
        file_parent.write_bytes(b"not a directory")
        for invalid in (directory, self.folder / "missing" / "report.html",
                        file_parent / "report.html"):
            with self.subTest(invalid=invalid):
                earlier.write_bytes(b"previous report")
                self.assertEqual(self.cli("--force", "-o", earlier, "-o", invalid), 2)
                self.assertEqual(earlier.read_bytes(), b"previous report")

    def test_missing_output_parent_prevents_partial_new_reports(self):
        earlier = self.folder / "report.json"
        missing = self.folder / "missing" / "report.html"
        self.assertEqual(self.cli("-o", earlier, "-o", missing), 2)
        self.assertFalse(earlier.exists())
        self.assertFalse(missing.parent.exists())

    @unittest.skipUnless(hasattr(os, "mkfifo"), "Named pipes are unavailable")
    def test_force_rejects_named_pipe_before_auditing(self):
        pipe = self.folder / "report.json"
        try:
            os.mkfifo(pipe)
        except OSError as exc:
            self.skipTest(f"Named pipes unavailable: {exc}")
        # Never attempt to open the pipe: an accidental write could hang.
        with patch("siftrows.cli.analyze", side_effect=AssertionError("Invalid destination reached audit")):
            self.assertEqual(self.cli("--force", "-o", pipe), 2)
        self.assertTrue(pipe.is_fifo())

    def symlink(self, path, target):
        try:
            path.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Symbolic links unavailable: {exc}")

    def test_output_symlink_loop_is_file_error_before_writing(self):
        earlier = self.folder / "first.json"
        earlier.write_bytes(b"previous report")
        loop = self.folder / "loop.html"
        self.symlink(loop, loop.name)
        self.assertEqual(self.cli("--force", "-o", earlier, "-o", loop), 2)
        self.assertEqual(earlier.read_bytes(), b"previous report")
        self.assertTrue(loop.is_symlink())

    def test_input_symlink_loop_is_file_error(self):
        loop = self.folder / "loop.csv"
        self.symlink(loop, loop.name)
        self.file = loop
        output = self.folder / "report.json"
        self.assertEqual(self.cli(), 2)
        self.assertEqual(self.cli("-o", output), 2)
        self.assertFalse(output.exists())

    def test_input_symlink_allowed_but_output_symlink_rejected(self):
        alias = self.folder / "alias.csv"
        self.symlink(alias, self.file.name)
        original = self.file.read_bytes()
        self.file = alias
        output = self.folder / "report.json"
        self.assertEqual(self.cli("-o", output), 0)
        before = output.read_bytes()
        linked_output = self.folder / "linked.json"
        self.symlink(linked_output, output.name)
        self.assertEqual(self.cli("--force", "-o", linked_output), 2)
        self.assertEqual(output.read_bytes(), before)
        self.assertEqual(self.file.read_bytes(), original)
