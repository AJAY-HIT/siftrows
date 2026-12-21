import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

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

    def test_rare_alarm_does_not_fail_strict_csv_audit(self):
        # Unique IDs isolate the IQR check from duplicate-row detection.
        df = pd.DataFrame({"id": range(12), "alarm": [0] * 10 + [1, 1]})
        df.to_csv(self.file, index=False)
        output = self.folder / "audit.json"
        self.assertEqual(self.cli("--fail-on-findings", "-o", output), 0)
        audit = json.loads(output.read_text())
        self.assertEqual(audit["findings"], [])
        self.assertEqual(audit["columns"][1]["outliers"], 0)

    def test_binary_iqr_exemption_preserves_data_quality_warnings(self):
        values = ["1", "1.0"] * 5 + ["0.0", "0", None, "inf"]
        report = analyze(pd.DataFrame({"alarm": values}))
        self.assertEqual(report.data["columns"][0]["outliers"], 0)
        self.assertNotIn("IQR outliers", flags(report))
        self.assertTrue({"Non-finite", "Missing values"} <= flags(report))

    def test_binary_features_still_participate_in_leakage_checks(self):
        y = [0] * 10 + [1]
        df = pd.DataFrame({"copy": y, "inverse": [1 - v for v in y], "target": y})
        report = analyze(df, target="target")
        self.assertNotIn("IQR outliers", flags(report))
        self.assertTrue({"Target copy", "Possible leakage", "Class imbalance"} <= flags(report))

    def test_zero_iqr_still_flags_non_binary_measurements(self):
        for reading in (99, 0.5):
            with self.subTest(reading=reading):
                report = analyze(pd.DataFrame({"sensor": [0] * 10 + [reading]}))
                self.assertEqual(report.data["columns"][0]["outliers"], 1)
                self.assertIn("IQR outliers", flags(report))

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
