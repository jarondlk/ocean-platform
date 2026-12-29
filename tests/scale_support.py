"""Sizes of the large catalogue tests.

They run small by default, but still over several pages of the largest page size
(500). `OCEAN_FULL_SCALE=1 pytest ...` runs them at full size.
"""
import os

FULL_SCALE = os.environ.get("OCEAN_FULL_SCALE") == "1"
# A multiple of 500 (whole pages) and of 4 (the source families share it equally).
DATASETS = 100_000 if FULL_SCALE else 4_000
LAST = DATASETS - 1
