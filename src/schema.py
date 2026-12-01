"""Output format for LLM extraction, plus validation and evidence checks.

Input:  the raw text an LLM returns (should be one JSON object), and the
        website text it was extracted from.
Output: a validated `Extraction` object, or an error message saying why the
        output is unusable.

Why this design:
- The LLM only extracts facts. It never scores risk; rules and models do that.
- Every field has three parts: value, status (found / not_stated) and a short
  evidence quote copied from the website. The quote lets code check that the
  value really comes from the text, instead of trusting the model.
- No self-reported confidence. LLM confidence is poorly calibrated, so
  uncertainty is measured with checkable signals instead: not_stated,
  evidence not found in the text, and mismatch with the merchant's declaration.
"""

import json
import re
import unicodedata
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

# Must match SEGMENTS in project 1 (src/generate_data.py), plus "other".
SITE_CATEGORIES = (
    "retail_physical", "digital_goods", "subscription", "travel",
    "events_ticketing", "food_delivery", "electronics", "other",
)
MAX_EVIDENCE_WORDS = 30
MAX_DAYS = 730  # anything longer is treated as a format error


class _FieldBase(BaseModel):
    """Shared rules: a found field needs a value and a quote; a missing one has neither."""
    model_config = ConfigDict(extra="forbid")

    status: Literal["found", "not_stated"]
    evidence: Optional[str] = None

    @model_validator(mode="after")
    def _check_consistency(self):
        if self.status == "found":
            if self.value is None or not self.evidence:
                raise ValueError("status 'found' needs both a value and evidence")
            if len(self.evidence.split()) > MAX_EVIDENCE_WORDS:
                raise ValueError(f"evidence longer than {MAX_EVIDENCE_WORDS} words")
        elif self.value is not None or self.evidence:
            raise ValueError("status 'not_stated' must have value and evidence set to null")
        return self


class CategoryField(_FieldBase):
    value: Optional[Literal[SITE_CATEGORIES]] = None


class RestrictedField(_FieldBase):
    value: Optional[Literal["none", "restricted", "prohibited"]] = None


class FulfilmentTypeField(_FieldBase):
    value: Optional[Literal["physical_shipping", "digital_instant",
                            "service_future_date", "subscription"]] = None


class RefundPolicyField(_FieldBase):
    value: Optional[Literal["full_refund", "partial_or_store_credit", "no_refunds"]] = None


class DaysField(_FieldBase):
    value: Optional[int] = Field(default=None, ge=0, le=MAX_DAYS)


class DateField(_FieldBase):
    value: Optional[date] = None   # JSON gives "YYYY-MM-DD"; pydantic converts it


class BoolField(_FieldBase):
    value: Optional[bool] = None


class Extraction(BaseModel):
    """The eleven facts extracted from one merchant website."""
    model_config = ConfigDict(extra="forbid")

    site_category: CategoryField
    restricted_category: RestrictedField
    fulfilment_type: FulfilmentTypeField
    max_fulfilment_days: DaysField          # a stated duration, e.g. "ships in 6-8 weeks"
    latest_service_date: DateField          # a stated date, e.g. the festival date; code turns it into days
    advance_payment: BoolField
    refund_policy: RefundPolicyField
    refund_window_days: DaysField
    recurring_billing: BoolField
    cancellation_terms_stated: BoolField
    business_identity_stated: BoolField


FIELD_NAMES = tuple(Extraction.model_fields)
# Fields that drive the onboarding decision; a failed evidence check here goes to manual review.
DECISION_FIELDS = ("site_category", "max_fulfilment_days", "refund_policy")


def fulfilment_days(ex: Extraction, as_of: date) -> Optional[int]:
    """Longest time from payment to delivery, combining a stated duration and a stated date.

    The LLM copies dates; this code does the arithmetic. In the pilot the model
    read an event date correctly but computed the number of days wrong, and the
    evidence check could not catch that. This value feeds delivery_lag_days -> EAD.
    """
    candidates = []
    if ex.max_fulfilment_days.status == "found":
        candidates.append(ex.max_fulfilment_days.value)
    d = ex.latest_service_date
    if d.status == "found" and d.value >= as_of:
        candidates.append((d.value - as_of).days)
    return max(candidates) if candidates else None


def parse_extraction(raw: str) -> tuple[Optional[Extraction], Optional[str]]:
    """Turn raw LLM output into an Extraction. Returns (result, None) or (None, error)."""
    text = raw.strip()
    # Some models wrap JSON in ```json ... ``` fences; strip them.
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return None, f"not valid JSON: {e}"
    try:
        return Extraction.model_validate(data), None
    except ValidationError as e:
        return None, f"schema error: {e.error_count()} problem(s): {e.errors()[0]['msg']}"


_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                         "–": "-", "—": "-", "−": "-", " ": " "})


def normalize(text: str) -> str:
    """Lower-case and unify quotes, dashes and whitespace before comparing text.

    Without this, a correct quote can fail the check just because the website
    uses curly quotes or a non-breaking space, which inflates manual reviews.
    """
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES).lower()
    return re.sub(r"\s+", " ", text).strip()


def evidence_found(evidence: str, source_text: str) -> bool:
    """True if the quote appears in the website text (after normalizing both)."""
    return normalize(evidence) in normalize(source_text)


def failed_evidence_fields(ex: Extraction, source_text: str) -> list[str]:
    """Names of 'found' fields whose evidence cannot be located in the source text."""
    return [name for name in FIELD_NAMES
            if getattr(ex, name).status == "found"
            and not evidence_found(getattr(ex, name).evidence, source_text)]


if __name__ == "__main__":
    # Self-check with a made-up example: run `python src/schema.py`.
    site = ("Welcome to Example Gadgets Ltd, 12 High Street, Leeds. "
            "Pre-orders ship 6–8 weeks after the campaign closes. "
            "Refunds are given as store credit only, within 14 days.")
    nf = {"value": None, "status": "not_stated", "evidence": None}
    good = {
        "site_category": {"value": "electronics", "status": "found",
                          "evidence": "Welcome to Example Gadgets Ltd"},
        "restricted_category": {"value": "none", "status": "found",
                                "evidence": "Example Gadgets Ltd"},
        "fulfilment_type": {"value": "physical_shipping", "status": "found",
                            "evidence": "Pre-orders ship"},
        "max_fulfilment_days": {"value": 56, "status": "found",
                                "evidence": "Pre-orders ship 6-8 weeks after the campaign closes."},
        "latest_service_date": nf,
        "advance_payment": {"value": True, "status": "found", "evidence": "Pre-orders"},
        "refund_policy": {"value": "partial_or_store_credit", "status": "found",
                          "evidence": "Refunds are given as store credit only"},
        "refund_window_days": {"value": 14, "status": "found", "evidence": "within 14 days"},
        "recurring_billing": nf,
        "cancellation_terms_stated": nf,
        "business_identity_stated": {"value": True, "status": "found",
                                     "evidence": "12 High Street, Leeds"},
    }

    ex, err = parse_extraction("```json\n" + json.dumps(good) + "\n```")
    assert err is None, err
    # Straight dash in the quote vs en dash on the site: still matches after normalizing.
    assert failed_evidence_fields(ex, site) == []
    print("1. valid output parsed; all evidence found in text")

    event = json.loads(json.dumps(good))
    event["latest_service_date"] = {"value": "2027-04-18", "status": "found",
                                    "evidence": "Welcome to Example Gadgets Ltd"}
    ex2, _ = parse_extraction(json.dumps(event))
    assert fulfilment_days(ex2, date(2026, 12, 1)) == 138      # date beats the 56-day duration
    assert fulfilment_days(ex, date(2026, 12, 1)) == 56
    print("2. days computed by code: 2026-12-01 -> 2027-04-18 = 138")

    fake = json.loads(json.dumps(good))
    fake["max_fulfilment_days"] = {"value": 2, "status": "found",
                                   "evidence": "All orders ship within 2 days."}
    ex, _ = parse_extraction(json.dumps(fake))
    assert failed_evidence_fields(ex, site) == ["max_fulfilment_days"]
    print("3. invented evidence caught: max_fulfilment_days")

    bad = json.loads(json.dumps(good))
    bad["refund_policy"] = {"value": "no_refunds", "status": "not_stated", "evidence": None}
    _, err = parse_extraction(json.dumps(bad))
    assert err is not None
    print("4. inconsistent field rejected:", err)

    _, err = parse_extraction("Sure! Here is the JSON you asked for.")
    assert err is not None
    print("5. non-JSON output rejected:", err)
    print("All checks passed.")
