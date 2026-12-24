# Changelog

## Unreleased

- Reject existing hard-linked CLI report files before writing, even with `--force`, to avoid overwriting other file paths.
- Reject invalid output destinations (missing or non-directory parents and non-regular files) before writing any CLI reports.
- Return file-error exit code 2 for circular symbolic links instead of an uncaught path-resolution exception.

## 0.1.0 — 2026-12-20

- Analyze CSV paths and pandas DataFrames locally.
- Check missing values, duplicate rows, mixed types, constant features, numeric outliers, correlations, target copies and class imbalance.
- Generate HTML, JSON and PDF reports. Use an optional nonzero exit status for automated reviews.
- Include a small synthetic example and a reference report.
