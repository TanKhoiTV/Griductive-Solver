"""Benchmark harness and table export for §4.5 (role D, Boundary 5)."""

from .harness import (
    ERROR_DASH,
    TABLE_HEADERS,
    BenchRecord,
    benchmark_puzzle,
    default_encode_kb,
    format_csv,
    format_latex_table,
    format_markdown_table,
    run_benchmark_suite,
)

__all__ = [
    "ERROR_DASH",
    "TABLE_HEADERS",
    "BenchRecord",
    "benchmark_puzzle",
    "default_encode_kb",
    "format_csv",
    "format_latex_table",
    "format_markdown_table",
    "run_benchmark_suite",
]
