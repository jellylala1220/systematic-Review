#!/usr/bin/env python3
"""Deduplicate BPR/VDF term hits and prepare the screening worklist."""

from bpr_vdf_pipeline import deduplicate_hits, ensure_dirs, prepare_screening_worklist


if __name__ == "__main__":
    ensure_dirs()
    deduplicate_hits()
    prepare_screening_worklist()
