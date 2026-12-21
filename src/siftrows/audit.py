import csv
from pathlib import Path

import numpy as np
import pandas as pd

from .report import Report


def _read(source):
    if isinstance(source, pd.DataFrame):
        frame = source.copy(deep=True)
    else:
        # Strict row widths prevent silent column shifts and accidental index inference.
        try:
            with Path(source).open(encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f, strict=True)
                header = next(reader, [])
                rows = []
                for row in reader:
                    if not row:
                        continue
                    if len(row) != len(header):
                        raise ValueError(f"Wrong field count near line {reader.line_num}.")
                    rows.append(row)
        except csv.Error as exc:
            raise ValueError("Malformed CSV. Check quotes and separators.") from exc
        frame = pd.DataFrame(rows, columns=header)
    if frame.empty:
        raise ValueError("Provide a header and at least one data row.")
    frame.columns = [str(c).strip() for c in frame.columns]
    if not all(frame.columns) or not frame.columns.is_unique:
        raise ValueError("Use unique, nonblank column names.")
    for col in frame:
        s = frame[col].astype("string").str.strip()
        frame[col] = s.mask(s.eq(""))
    return frame


def _iqr_outliers(observed):
    """Count IQR outliers among a feature's finite numeric observations."""
    # A rare 0 or 1 is a valid flag state even when both quartiles coincide.
    if observed.isin([0, 1]).all():
        return 0
    q1, q3 = observed.quantile([0.25, 0.75])
    spread = q3 - q1
    return int(((observed < q1 - 1.5 * spread) | (observed > q3 + 1.5 * spread)).sum())


def analyze(source, *, target=None, correlation=0.95, imbalance=0.90):
    """Inspect a UTF-8 CSV path or DataFrame. Optional target is categorical."""
    if not 0 < correlation <= 1 or not 0.5 <= imbalance <= 1:
        raise ValueError("Correlation must be in (0, 1] and imbalance in [0.5, 1].")
    df = _read(source)
    if target is not None and target not in df:
        raise ValueError("Target column not found.")
    n, width = df.shape
    duplicates = int(df.duplicated().sum())
    missing = int(df.isna().sum().sum())
    numeric, columns, findings = {}, [], []

    def warn(kind, names, note):
        findings.append({"check": kind, "columns": names, "detail": note})

    if duplicates:
        warn("Duplicate rows", [], f"{duplicates} repeat an earlier row. Check before splitting.")
    for name in df:
        s = df[name]
        nulls, unique = int(s.isna().sum()), int(s.nunique())
        if nulls:
            warn("Missing values", [name], f"{nulls} of {n} cells are blank or missing.")
        if unique == 1:
            warn("Constant", [name], "Only one distinct nonmissing value.")
        values = pd.to_numeric(s, errors="coerce").astype(float)
        present = int(s.count())
        finite = np.isfinite(values)
        count = int(finite.sum())
        bad = int(np.isinf(values).sum())
        if bad:
            warn("Non-finite", [name], f"{bad} infinite values excluded from statistics.")
        outliers = 0
        kind = "text" if present else "empty"
        if count and count + bad == present:
            kind = "numeric"
            numeric[name] = values.where(finite)
            if count >= 4 and name != target:
                outliers = _iqr_outliers(values[finite])
                if outliers:
                    warn("IQR outliers", [name], f"{outliers} outside 1.5 IQR fences. Review before removal.")
        elif count and count + bad < present:
            kind = "mixed"
            warn("Mixed values", [name], f"{count} of {present} nonblank values parse as finite numbers.")
        columns.append(dict(name=name, kind=kind, missing=nulls, distinct=unique, outliers=outliers))

    if target is not None:
        y = df[target]
        counts = y.value_counts()
        if not len(counts):
            warn("Empty target", [target], "No usable labels.")
        elif len(counts) == 1:
            warn("Single class", [target], "Only one observed class.")
        elif counts.iloc[0] / counts.sum() >= imbalance:
            warn("Class imbalance", [target], f"Largest class is {counts.iloc[0]/counts.sum():.1%} of labeled rows.")
        if len(counts) >= 2:
            for name in df:
                if name != target and df[name].equals(y):
                    warn("Target copy", [name, target], "Exact label copy. Exclude from candidate features.")

    if len(numeric) >= 2:
        matrix = pd.DataFrame(numeric).corr(min_periods=3)
        for i, a in enumerate(matrix):
            for b in matrix.columns[:i]:
                value = matrix.at[a, b]
                if abs(value) >= correlation:
                    is_target = target in (a, b)
                    if is_target and df[a].equals(df[b]):
                        continue
                    label = "Possible leakage" if is_target else "Correlated pair"
                    warn(label, [b, a], f"Pearson r = {value:.3f}. Check timing and provenance.")
    score = round(100 * (1 - missing/(n*width)) * (1 - duplicates/n), 2)
    return Report(dict(rows=n, width=width, missing=missing, duplicates=duplicates,
                       score=score, target=target, columns=columns, findings=findings))
