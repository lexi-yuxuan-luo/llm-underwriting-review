"""The only place in the project that calls an LLM.

Input:  model name, a system prompt, a user message, and two switches
        (JSON output on/off, thinking mode on/off).
Output: a dict with the model's text reply plus metadata: the model version
        the API says it used, token counts, and the call date.

Why this design:
- One function for every model, so switching models is a config change.
- Every reply is cached on disk, keyed by a hash of the full request. Rerunning
  an evaluation reads the cache: no cost, same answer, works in CI without
  an API key. LLM output is not deterministic, so the cache is also what makes
  the reported numbers reproducible.
- The cache stores the model version the API reports, not just the name we
  asked for, so it is clear later which model produced each result.
- Thinking mode is off by default: extraction does not need long reasoning,
  and reasoning tokens are billed as output.
"""

import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

MAX_ATTEMPTS = 3


def _cache_key(request: dict) -> str:
    blob = json.dumps(request, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:24]


def call_llm(model: str, system: str, user: str,
             json_output: bool = True, thinking: bool = False,
             temperature: float = 0.0) -> dict:
    """Return {'text', 'model_reported', 'input_tokens', 'output_tokens', 'called_at', 'cached'}."""
    request = {"model": model, "system": system, "user": user,
               "json_output": json_output, "thinking": thinking,
               "temperature": temperature}
    path = config.CACHE_DIR / f"{_cache_key(request)}.json"

    if path.exists():
        record = json.loads(path.read_text(encoding="utf-8"))
        return {**record["response"], "cached": True}

    api_key = os.environ.get(config.API_KEY_ENV)
    if not api_key:
        raise RuntimeError(
            f"No cached result and {config.API_KEY_ENV} is not set. "
            "Run this step in GitHub Actions, where the key is stored as a secret.")

    from openai import OpenAI  # imported here so cache-only runs need no SDK
    client = OpenAI(api_key=api_key, base_url=config.BASE_URL)

    kwargs = {
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "temperature": temperature,
        # Bailian's switch for thinking mode; passed through the SDK as an extra field.
        "extra_body": {"enable_thinking": thinking},
    }
    if json_output:
        kwargs["response_format"] = {"type": "json_object"}

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            resp = client.chat.completions.create(**kwargs)
            break
        except Exception as e:  # network errors, rate limits, 5xx
            if attempt == MAX_ATTEMPTS:
                raise
            wait = 5 * attempt
            print(f"  call failed ({type(e).__name__}: {e}); retrying in {wait}s")
            time.sleep(wait)

    response = {
        "text": resp.choices[0].message.content,
        "model_reported": resp.model,
        "input_tokens": resp.usage.prompt_tokens,
        "output_tokens": resp.usage.completion_tokens,
        "called_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    # The user message can contain the raw text of a real website, which must not
    # be published, so the cache keeps only its fingerprint and length.
    stored_request = {**request, "user": {
        "sha256": hashlib.sha256(user.encode("utf-8")).hexdigest(), "chars": len(user)}}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"request": stored_request, "response": response},
                               ensure_ascii=False, indent=2), encoding="utf-8")
    return {**response, "cached": False}
