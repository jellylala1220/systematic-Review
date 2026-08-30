#!/usr/bin/env python3
"""Generate candidate PRISMA counts, synthesis tables, figures, and logs."""

from bpr_vdf_pipeline import ensure_dirs, generate_tables_and_logs, validate_outputs


if __name__ == "__main__":
    ensure_dirs()
    generate_tables_and_logs()
    validate_outputs()
