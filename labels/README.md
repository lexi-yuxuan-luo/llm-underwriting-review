# Labels

Human labels for the real-site test set are entered in a Google Sheet (owner only), then exported here as `real_sites.csv` before evaluation.

- MVP batch: 30 sites (`batch = mvp` in `sites.csv`), 10 labeled blind and 20 reviewed, split at random with seed 20261201 (`group` column).
- Review group: the "Your label" column starts with the Qwen pre-label (`data/prelabels/`); the labeler keeps or corrects it.
- Definitions: `labeling_guide.md`.
