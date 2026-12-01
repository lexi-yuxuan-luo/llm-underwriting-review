"""All settings in one place: model names, API endpoint, paths, thresholds.

Change a model here and every script picks it up; nothing else in the code
names a model or an endpoint.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent

# --- LLM access (Alibaba Cloud Bailian / Model Studio, OpenAI-compatible API) ---
# The API key is read from the environment variable below. In GitHub Actions
# it comes from the repository secret of the same name; it is never in code.
API_KEY_ENV = "DASHSCOPE_API_KEY"
BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"

# Dated model versions are pinned on purpose: an alias such as "deepseek-flash"
# can silently switch to a newer model, which would make results irreproducible.
EXTRACT_MODEL = "deepseek-v4.1-flash-1017"   # reads websites (DeepSeek)
GENERATE_MODEL = "qwen3.7-plus"              # writes synthetic websites (different vendor)
PRELABEL_MODEL = "qwen3.7-max"               # pre-fills labels for human review

# --- Cache: every LLM response is stored, so evaluation reruns cost nothing ---
CACHE_DIR = ROOT / "data" / "llm_cache"

# --- Real websites ---
SITES_FILE = ROOT / "sites.csv"                   # site list (repo is private while in development)
RAW_SITES_DIR = ROOT / "data" / "raw_sites"       # raw page text: never committed (.gitignore)
FETCH_LOG = ROOT / "data" / "fetch_log.csv"
EXTRACTIONS_DIR = ROOT / "data" / "extractions"
PRELABELS_DIR = ROOT / "data" / "prelabels"

# --- Project 1 (merchant-risk-reserve-engine), used from step 4 onwards ---
PROJECT1_DIR = ROOT.parent / "merchant-risk-reserve-engine"
