"""The part no model touches: are the quotes real, do the sums add up, is there time, and what is the verdict."""
import json
import re
import unicodedata
from datetime import date
from functools import cache
from pathlib import Path

from .notice import Notice
from .read import Reading

DATA = Path(__file__).resolve().parent.parent / "data"
CHECKS = ("work", "turnover", "references", "certificates", "people", "insurance")
MIN_QUOTE = 12  # shorter runs of letters could match by chance


@cache
def rates() -> dict:
    return json.loads((DATA / "rates.json").read_text(encoding="utf-8"))


def euros(amount: float, currency: str | None) -> float | None:
    rate = rates().get((currency or "").upper())
    return amount / rate if isinstance(rate, (int, float)) else None


def _letters(text: str) -> tuple[str, list[int]]:
    """Only letters and digits, lower case, with the position each one came from."""
    kept, places = [], []
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFKC", ch).lower():
            if c.isalnum():
                kept.append(c)
                places.append(i)
    return "".join(kept), places


def find_quote(notice: Notice, quote: str) -> list[int] | None:
    """[item, start, end] of the quote in the notice, or None. Spaces, case and punctuation may differ; words may not."""
    wanted, _ = _letters(quote)
    if len(wanted) < MIN_QUOTE:
        return None
    for n, item in enumerate(notice.items):
        body, places = _letters(item.text)
        at = body.find(wanted)
        while at >= 0:
            start, end = places[at], places[at + len(wanted) - 1] + 1
            whole = (start == 0 or not item.text[start - 1].isalnum()) and (
                end == len(item.text) or not item.text[end].isalnum())
            if whole:
                return [n, start, end]
            at = body.find(wanted, at + 1)
    return None


def _short(value: float) -> str:
    return f"€{value:,.0f}"


def compare_turnover(check: dict, company: dict) -> dict | None:
    """Work out the sum the notice describes. None when there is nothing to compute."""
    need = euros(check["amount"], check["currency"]) if check["amount"] else None
    if need is None:
        return None
    figures = [v for _, v in sorted(company["turnover_eur"].items(), reverse=True)]
    figures = figures[:check["years"] or len(figures)]
    if (check["years"] or 0) > len(figures):
        return {"status": "check", "sum": f"The company has figures for {len(figures)} years; the notice asks for {check['years']}."}
    have, how = {
        "each_year": (min(figures), "lowest year"), "average": (sum(figures) / len(figures), "average"),
        "latest_year": (figures[0], "latest year"), "best_year": (max(figures), "best year"),
        "sum_of_years": (sum(figures), f"{len(figures)} years together"),
        "not_applicable": (min(figures), "lowest year"),
    }[check["basis"]]
    return {"status": "met" if have >= need else "not_met", "sum": f"Asks for {_short(need)}. Company: {_short(have)} ({how})."}


def compare_insurance(check: dict, company: dict) -> dict | None:
    need = euros(check["amount"], check["currency"]) if check["amount"] else None
    if need is None:
        return None
    have = company["liability_insurance_eur"]
    return {"status": "met" if have >= need else "not_met", "sum": f"Asks for {_short(need)}. Company: {_short(have)}."}


def facts(notice: Notice, company: dict, today: date) -> list[dict]:
    """Checks that need no reading: size, time, and conditions the notice carries as coded fields."""
    found = []
    size = euros(notice.value, notice.currency) if notice.value else None
    limit = company["largest_contract_eur"]
    if size and size > limit:
        found.append({"stops": True, "text": f"Worth {_short(size)}, above the company's limit of {_short(limit)}."})
    if notice.deadline:
        days = (date.fromisoformat(notice.deadline) - today).days
        if days < 0:
            found.append({"stops": True, "text": "The deadline has passed."})
        elif days < 14:
            found.append({"stops": False, "text": f"Only {days} days left to bid."})
    for item in notice.items:
        if "Reserved participation" in item.label:
            found.append({"stops": True, "text": f"Reserved for certain bidders ({item.text})."})
        if "Security clearance required" in item.label:
            found.append({"stops": False, "text": "Needs a security clearance."})
        if "Languages accepted" in item.label:
            accepted = item.text.split(", ")
            if not set(accepted) & set(company["works_in"]):
                found.append({"stops": False, "text": f"The bid must be written in {' or '.join(accepted)}: budget for a translator."})
    return list({f["text"]: f for f in found}.values())


def decide(notice: Notice, reading: Reading, company: dict, today: date) -> dict:
    checks = []
    for name in CHECKS:
        check = getattr(reading, name).model_dump()
        check["name"], check["said"] = name, check["status"]
        check["place"] = find_quote(notice, check["quote"])
        sums = None
        if name == "turnover":
            sums = compare_turnover(check, company)
        elif name == "insurance":
            sums = compare_insurance(check, company)
        if sums:
            check.update(sums)
        if check["status"] != "not_stated" and not check["place"]:
            check["status"] = "unproven"  # a requirement that is not in the notice decides nothing
        checks.append(check)
    found = facts(notice, company, today)
    for blocker in reading.other:
        place = find_quote(notice, blocker.quote)
        if place:
            found.append({"stops": False, "ask": True, "text": blocker.condition, "quote": blocker.quote, "place": place})

    states = {c["status"] for c in checks}
    if "not_met" in states or any(f["stops"] for f in found):
        verdict = "skip"
    elif states & {"check", "unproven"} or any(f.get("ask") for f in found):
        verdict = "ask"
    else:
        verdict = "look"
    return {"verdict": verdict, "summary": reading.summary, "checks": checks, "facts": found}
