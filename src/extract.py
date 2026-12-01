"""Ask the LLM to extract the eleven fields from a website's text, then check the answer.

Input:  website text (for real sites: data/raw_sites/<site_id>.txt from fetch_sites.py)
Output: data/extractions/<site_id>.json with
        - the validated extraction (or null if the output was unusable)
        - format errors, if any
        - fields whose evidence quote cannot be found in the website text
        - model version, tokens and date of the call

Checks, in order:
1. Format: the reply must parse into schema.Extraction. If not, ask once more,
   telling the model what was wrong. If it fails again, the site goes to manual review.
2. Evidence: every quote must appear in the website text (after normalizing).
   A quote that cannot be found suggests the value was invented.
The decision about the merchant is NOT made here; review_rules.py does that.
"""

import csv
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from src.llm_client import call_llm  # noqa: E402
from src.schema import failed_evidence_fields, fulfilment_days, parse_extraction  # noqa: E402

PROMPT_FILE = config.ROOT / "prompts" / "extract.md"


def extract(site_text: str, as_of: date, model: str = config.EXTRACT_MODEL) -> dict:
    system = PROMPT_FILE.read_text(encoding="utf-8")
    user = f"Website text:\n\n{site_text}"
    calls, errors = [], []

    for attempt in (1, 2):
        r = call_llm(model, system, user, json_output=True, thinking=False)
        calls.append({k: r[k] for k in ("model_reported", "input_tokens",
                                        "output_tokens", "called_at", "cached")})
        ex, err = parse_extraction(r["text"] or "")
        if ex is not None:
            break
        errors.append(err)
        # Second attempt: same text, plus the reason the first answer was rejected.
        user = (f"Website text:\n\n{site_text}\n\n"
                f"Your previous answer was rejected: {err}. Return a corrected JSON object.")

    return {
        "extraction": ex.model_dump(mode="json") if ex else None,
        # Days computed by code from the stated duration and/or date (feeds EAD).
        "fulfilment_days": fulfilment_days(ex, as_of) if ex else None,
        "as_of": as_of.isoformat(),
        "format_errors": errors,
        "evidence_not_found": failed_evidence_fields(ex, site_text) if ex else None,
        "calls": calls,
    }


def main(model: str = config.EXTRACT_MODEL, out_dir: Path = config.EXTRACTIONS_DIR):
    """Run one model over every real site that was fetched successfully."""
    with open(config.FETCH_LOG, newline="", encoding="utf-8") as f:
        log = list(csv.DictReader(f))
    out_dir.mkdir(parents=True, exist_ok=True)
    for row in log:
        if row["status"] != "ok":
            print(f"{row['site_id']}: skipped ({row['status']})")
            continue
        text = (config.RAW_SITES_DIR / f"{row['site_id']}.txt").read_text(encoding="utf-8")
        as_of = date.fromisoformat(row["fetched_on"]) if row.get("fetched_on") else date.today()
        try:
            result = extract(text, as_of, model)
        except Exception as e:  # one failed site must not stop the batch
            print(f"{row['site_id']}: CALL FAILED ({type(e).__name__}: {e})")
            continue
        result["site_id"] = row["site_id"]
        out = out_dir / f"{row['site_id']}.json"
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        ok = "ok" if result["extraction"] else "FORMAT FAILED"
        print(f"{row['site_id']}: {ok}; days {result['fulfilment_days']}; evidence not found: "
              f"{result['evidence_not_found']}; tokens "
              f"{sum(c['input_tokens'] for c in result['calls'])} in / "
              f"{sum(c['output_tokens'] for c in result['calls'])} out")


if __name__ == "__main__":
    main()
