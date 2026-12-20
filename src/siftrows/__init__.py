"""Aggregate quality checks for local CSV files and pandas DataFrames."""
from .audit import analyze
from .report import Report

__all__ = ["analyze", "Report"]
