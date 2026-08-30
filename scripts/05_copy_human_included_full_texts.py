#!/usr/bin/env python3
"""Copy old full-text markdowns only after human inclusion decisions exist."""

from bpr_vdf_pipeline import copy_eligible_full_texts, ensure_dirs


if __name__ == "__main__":
    ensure_dirs()
    copy_eligible_full_texts()
