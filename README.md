# SiftRows

[![Tests](https://github.com/AJAY-HIT/siftrows/actions/workflows/check.yml/badge.svg)](https://github.com/AJAY-HIT/siftrows/actions/workflows/check.yml)

A local Python library and command-line tool for auditing tabular data before training a model. Inspect a UTF-8 CSV or pandas DataFrame, get a review queue, and export aggregate HTML, JSON and PDF reports. SiftRows neither changes the source data nor sends it to a service.

[Interactive walkthrough](https://ajay-hit.github.io/siftrows/) · [View the sample audit](https://ajay-hit.github.io/siftrows/report.html)

**Try the [sample CSV](https://github.com/AJAY-HIT/siftrows/blob/main/examples/inspections.csv).** Its quality score is 90.58, but a feature copies every target label. The copy would make a model look better than it is. Review individual findings before trusting a score.

## Install from PyPI

Use Python 3.10 or newer in a fresh virtual environment. Install [SiftRows 0.1.0](https://pypi.org/project/siftrows/0.1.0/) from PyPI.

```sh
python -m pip install siftrows==0.1.0
```

Save the [example inspections.csv](https://raw.githubusercontent.com/AJAY-HIT/siftrows/v0.1.0/examples/inspections.csv) in your working directory. For your own CSV, replace `inspections.csv` and `fault` with your filename and label column. Omit `--target fault` for unlabeled data.

```sh
python -m siftrows inspections.csv --target fault -o report.html
```

Which finding changed what you would do next? [Share feedback](https://github.com/AJAY-HIT/siftrows/issues/new?template=feedback.yml) with a made-up example. Keep your original data and reports private.

## Run the sample from source

Use Python 3.10 or newer, preferably in a fresh virtual environment. The commands below clone and install the development version. The [GitHub release](https://github.com/AJAY-HIT/siftrows/releases/tag/v0.1.0) also includes the original distributions and their checksums.

```sh
git clone https://github.com/AJAY-HIT/siftrows.git
cd siftrows
python -m pip install .
python -m siftrows examples/inspections.csv --target fault -o report.html -o report.pdf -o report.json
```

The sample contains 12 rows, one missing cell, one repeated row and a copied target. Open report.html to compare columns. Remove fault_copy from your model inputs and investigate why it entered the dataset. A correlation flag alone cannot establish leakage.

## Python API

```python
from siftrows import analyze

report = analyze("examples/inspections.csv", target="fault", correlation=0.95, imbalance=0.90)
print(report.score)
for issue in report.findings:
    print(issue["check"], issue["columns"], issue["detail"])
report.export_html("review.html")
report.export_json("review.json")
report.export_pdf("review.pdf")
```

A pandas DataFrame is also accepted. The API export methods write the supplied path directly. Use a separate output path. The CLI requires `--force` to replace an existing report and rejects input-file aliases.

## Experiment with 4,800 simulated inspections

[Bearing Lab](https://github.com/AJAY-HIT/predictive-maintenance-industrial-machinery) generates sensor readings for 100 fictional machines. Try adding the answer to the model inputs by mistake. Will the score change?

With SiftRows installed, run these commands in a new directory using Python 3.12. The checkout pins the simulator version for this experiment.

```sh
git clone https://github.com/AJAY-HIT/predictive-maintenance-industrial-machinery.git
cd predictive-maintenance-industrial-machinery
git checkout --detach df7066f27bcf0e3135b250e29e4fa71715facab5
python -m pip install -r requirements.txt
```

Run this Python snippet from the simulator directory. It works in memory and leaves the training code unchanged.

```python
import pandas as pd
from app import generate
from siftrows import analyze

readings, labels, _ = generate(seed=42)
data = pd.DataFrame(readings, columns=["vibration", "temperature", "load", "hours"])
data["fault"] = labels
for case, frame in [("original", data), ("copied", data.assign(fault_copy=labels))]:
    audit = analyze(frame, target="fault")
    copies = [f["columns"] for f in audit.findings if f["check"] == "Target copy"]
    print(case, len(frame), audit.score, copies)
```

```text
original 4800 100.0 []
copied 4800 100.0 [['fault_copy', 'fault']]
```

Both tables have complete, unique rows. Only the second has a column that gives away the answer. The snippet filters the findings to show exact copies. Review the full report for other warnings and check that each feature is available when making predictions.

## Checks and interpretation

| Check | How to read it |
| --- | --- |
| Missing values | Empty or whitespace-only cells and pandas nulls. Literal strings such as NA are retained. |
| Duplicate rows | Repeated rows after trimming surrounding whitespace and converting values to strings. Leading zeros in CSV identifiers remain distinct. |
| Mixed or constant columns | Numeric and text values together, or a single nonmissing value. |
| IQR outliers | Finite numeric features with at least four observations, outside the 1.5×IQR fences. Some legitimate rare values will be flagged. |
| Correlated features | Absolute Pearson correlation at least 0.95 by default, with at least three jointly observed values. |
| Potential target leakage | Exact copies of a varying target, or numeric relationships above the correlation threshold. Inspect feature availability at prediction time. |
| Class imbalance | The largest class reaches 90% of labeled rows by default. Use a classification label as the optional target. |

**Score** = 100 × (1 − missing cells / total cells) × (1 − duplicate rows / total rows). This measures completeness and row uniqueness only. A perfect score can still hide leakage or bias.

### Check a suspected label copy with missing cells

The exact target-copy check compares entire columns, including missing-value positions. If a copied categorical feature has a blank where the target has a label, the exact-copy warning can be absent. For example:

```python
import pandas as pd
from siftrows import analyze

data = pd.DataFrame({"id": range(12), "label": ["fault", "normal"] * 6})
data["candidate"] = data["label"].copy()
data.loc[0, "candidate"] = None
report = analyze(data, target="label")
print([finding["check"] for finding in report.findings])

# Compare only rows where both the candidate feature and label are observed.
pair = data[["candidate", "label"]].astype("string")
pair = pair.apply(lambda col: col.str.strip().replace("", pd.NA))
joint = pair.dropna()
print("Matching pairs:", int(joint["candidate"].eq(joint["label"]).sum()), "of", len(joint))
print("Labeled rows covered:", len(joint), "of", int(pair["label"].notna().sum()))
print("Distinct labels in overlap:", joint["label"].nunique())
```

```text
['Missing values']
Matching pairs: 11 of 11
Labeled rows covered: 11 of 12
Distinct labels in overlap: 2
```

Replace `data` and the column names with your own DataFrame and suspected feature. The additional comparison is a manual diagnostic, not an automatic leakage warning. Check the number of paired observations, coverage, class diversity and feature provenance together. Perfect agreement on only two rows or only one class is weak evidence; class imbalance and chance agreement can also mislead. Investigate when the feature was generated and whether it is available at prediction time before deciding to remove it. The comparison works on a separate table and does not modify the source data.

## Automation

Use `siftrows input.csv --fail-on-findings -o audit.json`. Exit codes are 0 for success, 1 when the flag is set and a finding exists, and 2 for invalid input or file errors. For a selective policy, inspect report.findings in Python instead of failing on every warning.

## Scope

The complete file must fit in memory. Pairwise correlations use memory quadratic in numeric column count. Use trusted, well-formed comma-separated inputs. Embedded newlines and quoted commas are supported. Blank headers, duplicate headers and ragged rows are rejected. HTML and JSON retain Unicode names. The PDF uses standard fonts and may not display all scripts. Reports omit raw rows, but column names and summary counts can be sensitive.

## Development

Run `python -m pip install -e .` and `python -m unittest discover -s tests -v`. See the [contribution guide](https://github.com/AJAY-HIT/siftrows/blob/main/CONTRIBUTING.md), [security policy](https://github.com/AJAY-HIT/siftrows/blob/main/SECURITY.md) and [MIT license](https://github.com/AJAY-HIT/siftrows/blob/main/LICENSE). Bug reports should contain invented data only.
