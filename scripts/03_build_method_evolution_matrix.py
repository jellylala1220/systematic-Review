#!/usr/bin/env python3
"""Build the metadata-level method evolution extraction matrix."""

from bpr_vdf_pipeline import build_extraction_matrix, ensure_dirs


if __name__ == "__main__":
    ensure_dirs()
    build_extraction_matrix()
