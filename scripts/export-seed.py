#!/usr/bin/env python3
"""Turn an existing question bank into a seed folder, for your own preloaded build.

    python scripts/export-seed.py --db "<path to your bank .db>" --out seed-local

The folder is git-ignored. Build your personal app with SUPERTUTOR_SEED_DIR pointing at it. Do not publish it: question
banks from the College Board and other publishers are not yours to redistribute.
"""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[1]))
from supertutor.seed import export_seed  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--db", required=True, type=Path)
parser.add_argument("--out", required=True, type=Path)
args = parser.parse_args()
print(f"exported {export_seed(args.db, args.out)} questions to {args.out}")
