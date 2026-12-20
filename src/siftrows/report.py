import json
from dataclasses import dataclass
from html import escape
from pathlib import Path


@dataclass
class Report:
    data: dict

    @property
    def score(self):
        return self.data["score"]

    @property
    def findings(self):
        return self.data["findings"]

    def export_json(self, path):
        Path(path).write_text(json.dumps(self.data, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    def export_html(self, path):
        d = self.data
        cards = "".join(f"<article>{k}<b>{v}</b></article>" for k, v in [
            ("Rows", d["rows"]), ("Columns", d["width"]), ("Missing cells", d["missing"]),
            ("Duplicate rows", d["duplicates"]), ("Quality / 100", self.score)])
        rows = []
        for c in d["columns"]:
            percent = 100*c["missing"]/d["rows"]
            rows.append(f"""<tr><th>{escape(c['name'])}</th><td>{c['kind']}</td>
              <td><meter value="{percent}" min="0" max="100"></meter> {percent:.1f}%</td>
              <td>{c['distinct']}</td><td>{c['outliers']}</td></tr>""")
        issues = "".join(
            f"<li><b>{f['check']}</b> <code>{escape(' · '.join(f['columns']))}</code>"
            f"<p>{escape(f['detail'])}</p></li>" for f in self.findings)
        page = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SiftRows · Dataset audit</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f2f5f8;color:#192b40;font:16px/1.5 system-ui}
main{max-width:1040px;width:92%;margin:40px auto}small{color:#12645b;letter-spacing:.15em;font-weight:750}
h1{font-size:clamp(32px,5vw,52px);letter-spacing:-.05em;margin:6px 0 22px}h2{letter-spacing:-.03em}
section,article{padding:18px;background:white;border-radius:14px;border:1px solid #dce2e9}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(138px,1fr));gap:12px}
article{font-size:14px;color:#435669}article b{display:block;font-size:28px;color:#10655f}
p{margin:6px 0;color:#506275}.note{font-size:14px;margin-bottom:28px}
table{border-collapse:collapse;width:100%;text-align:left}td,th{padding:11px;border-bottom:1px solid #e4e9ee}
section{overflow:auto}td{white-space:nowrap}meter{width:95px}li{margin:14px 0;break-inside:avoid}
code{color:#88401e;overflow-wrap:anywhere}ul{padding-left:22px}a{color:#11645d}
</style><main><small>SIFTROWS / DATA QUALITY</small><h1>Dataset audit</h1>"""
        page += f"""<div class="grid">{cards}</div>
<p class="note">Score = 100 × complete cell fraction × nonduplicate row fraction.
Other warnings are separate checks. This is not a model accuracy estimate.</p>
<h2>Column profile</h2><section><table><thead><tr><th>Column</th><th>Type</th>
<th>Missing</th><th>Distinct</th><th>IQR flags</th></tr></thead><tbody>{''.join(rows)}</tbody></table></section>
<h2>Review queue ({len(self.findings)})</h2><section><ul>{issues or '<li>No findings for these checks.</li>'}</ul></section>
<p class="note">Generated locally with <a href="https://github.com/AJAY-HIT/siftrows">SiftRows</a>.
Column names appear in this report. Review before sharing.</p></main></html>"""
        Path(path).write_text(page, encoding="utf-8")

    def export_pdf(self, path):
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        styles = getSampleStyleSheet()
        d = self.data
        items = [Paragraph("SiftRows | Dataset audit", styles["Title"])]

        def line(text, style="BodyText"):
            items.append(Paragraph(escape(text), styles[style]))
            items.append(Spacer(1, 5))

        line(f"{d['rows']} rows, {d['width']} columns, {d['missing']} missing cells, "
             f"{d['duplicates']} duplicate rows.")
        line(f"Quality score: {self.score}/100. Computed from completeness and row uniqueness only.")
        line("Column profile", "Heading2")
        for c in d["columns"]:
            line(f"{c['name']} ({c['kind']}) | Missing: {c['missing']} | "
                 f"Distinct: {c['distinct']} | IQR flags: {c['outliers']}")
        line(f"Review queue ({len(self.findings)})", "Heading2")
        for f in self.findings:
            line(f"{f['check']} - {', '.join(f['columns'])}", "Heading3")
            line(f["detail"])
        SimpleDocTemplate(str(path), title="SiftRows dataset audit").build(items)
