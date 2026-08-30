#!/usr/bin/env python3
"""Build source manifest and filter BPR/VDF term-hit rows."""

from bpr_vdf_pipeline import build_manifest_and_filter, ensure_dirs


if __name__ == "__main__":
    ensure_dirs()
    build_manifest_and_filter()
