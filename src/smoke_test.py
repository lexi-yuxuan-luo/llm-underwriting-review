"""First live test: can we reach each model, with thinking off and JSON output on?

Run in GitHub Actions (Actions tab -> "LLM smoke test" -> Run workflow).
Costs well under 0.1 yuan. Prints, for each model: the reply, the model
version the API reports, token counts, and whether the reply parses as JSON.
Results are cached in data/llm_cache/ and committed back to the repo.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from src.llm_client import call_llm  # noqa: E402

SYSTEM = "You extract facts from merchant websites. Reply with one JSON object only."
USER = ('Website text: "Pre-orders ship 6-8 weeks after the campaign closes. '
        'Refunds as store credit only." '
        'Return JSON with keys "max_fulfilment_days" (integer, your best single number) '
        'and "evidence" (the exact sentence you used).')

failures = 0
for model in (config.EXTRACT_MODEL, config.GENERATE_MODEL, config.PRELABEL_MODEL):
    print(f"\n=== {model} ===")
    try:
        r = call_llm(model, SYSTEM, USER, json_output=True, thinking=False)
    except Exception as e:
        failures += 1
        print(f"FAILED: {type(e).__name__}: {e}")
        continue
    print("reply:         ", r["text"])
    print("model reported:", r["model_reported"])
    print("tokens in/out: ", r["input_tokens"], "/", r["output_tokens"])
    print("from cache:    ", r["cached"])
    try:
        json.loads(r["text"])
        print("valid JSON:     yes")
    except (json.JSONDecodeError, TypeError):
        print("valid JSON:     NO")

sys.exit(1 if failures else 0)
