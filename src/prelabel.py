"""Pre-fill labels for real sites with a second model, for a human to review.

Input:  data/raw_sites/<site_id>.txt and data/fetch_log.csv (from fetch_sites.py)
Output: data/prelabels/<site_id>.json, same format as data/extractions/

Why a second model: the pre-labels become part of the answer key after human
review, so they must not come from the model being tested (DeepSeek). Qwen
pre-labels with the same prompt and field definitions; the human then checks
each value against its quote. A blind subset labeled without pre-labels
measures how much the pre-labels bias the review.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from src.extract import main  # noqa: E402

if __name__ == "__main__":
    main(model=config.PRELABEL_MODEL, out_dir=config.PRELABELS_DIR)
