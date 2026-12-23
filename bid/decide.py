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


TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]+")
AMOUNT = re.compile(r"\d{1,3}(?:[ .,'\u00a0\u202f]\d{3})+(?:[.,]\d{1,2})?(?!\d)|\d+(?:[.,]\d+)?")


def _tokens(text: str) -> list[tuple[str, int, int]]:
    """Words and numbers, with their positions. A number keeps its separators: 1.5 is not 15."""
    return [(m[0].casefold(), m.start(), m.end()) for m in TOKEN.finditer(text)]


def find_quote(notice: Notice, quote: str) -> list[int] | None:
    """[item, start, end] of the quote in the notice, or None. Spaces, case and punctuation may differ; words may not."""
    wanted = [t for t, _, _ in _tokens(unicodedata.normalize("NFC", quote))]
    if sum(map(len, wanted)) < MIN_QUOTE:
        return None
    for n, item in enumerate(notice.items):
        body = _tokens(item.text)
        words = [t for t, _, _ in body]
        for at in range(len(words) - len(wanted) + 1):
            if words[at:at + len(wanted)] == wanted:
                return [n, body[at][1], body[at + len(wanted) - 1][2]]
    return None


def says_amount(quote: str, amount: float) -> bool:
    """Is this amount written in the quote, in full or as "1.5 million" in any language?"""
    for m in AMOUNT.finditer(quote):
        whole, cents = re.fullmatch(r"(.*?)(?:[.,](\d{1,2}))?", m[0]).groups()
        value = float(re.sub(r"\D", "", whole) + "." + (cents or "0"))
        followed_by_word = re.match(r"\s*[^\W\d_]{2,}", quote[m.end():])
        scales = (1, 1e3, 1e6, 1e9) if value < 1000 and followed_by_word else (1,)
        if any(abs(value * scale - amount) < 0.01 for scale in scales):
            return True
    return False


def _short(value: float) -> str:
    return f"€{value:,.0f}"


def compare(name: str, check: dict, company: dict) -> dict | None:
    """The sum behind a turnover or insurance requirement. None when there is nothing to compute."""
    if check["status"] == "not_stated" or not check["amount"]:
        return None
    if not says_amount(check["quote"], check["amount"]):
        return {"status": "check", "sum": "The amount is not written in the quote, so nothing was compared."}
    need = euros(check["amount"], check["currency"])
    if need is None:
        return {"status": "check", "sum": f"There is no exchange rate for {check['currency'] or 'this currency'}."}
    if name == "insurance":
        have, how = company["liability_insurance_eur"], ""
    else:
        figures = [v for _, v in sorted(company["turnover_eur"].items(), reverse=True)]
        if (check["years"] or 0) > len(figures):
            return {"status": "check",
                    "sum": f"The company has figures for {len(figures)} years; the notice asks for {check['years']}."}
        figures = figures[:check["years"] or len(figures)]
        have, how = {
            "each_year": (min(figures), " (lowest year)"), "average": (sum(figures) / len(figures), " (average)"),
            "latest_year": (figures[0], " (latest year)"), "best_year": (max(figures), " (best year)"),
            "sum_of_years": (sum(figures), f" ({len(figures)} years together)"),
            "not_applicable": (min(figures), " (lowest year)"),
        }[check["basis"]]
    return {"status": "met" if have >= need else "not_met", "sum": f"Asks for {_short(need)}. Company: {_short(have)}{how}."}


def _point(notice: Notice, label: str) -> dict:
    """The line of the notice where a coded field is written, so that the page can show it."""
    for n, item in enumerate(notice.items):
        if item.label.endswith(label):
            return {"quote": item.text, "place": [n, 0, len(item.text)]}
    return {}


def _against_limit(value: float, currency: str | None, limit: float) -> tuple[bool | None, str]:
    size = euros(value, currency)
    if size is None:
        return None, f"Worth {value:,.0f} {currency}, and there is no exchange rate for it."
    return size > limit, f"Worth {_short(size)}, above the company's limit of {_short(limit)}."


def facts(notice: Notice, company: dict, today: date) -> list[dict]:
    """Checks that need no reading: size, time, and conditions the notice carries as coded fields.

    A tender with lots is ruled out only when every lot is.
    """
    found, limit = [], company["largest_contract_eur"]
    lots = notice.lots
    single = len(lots) < 2
    if notice.value and (single or not all(lot.value for lot in lots)):
        over, text = _against_limit(notice.value, notice.currency, limit)
        if over is None or over:
            stops = bool(over) and single
            found.append({"stops": stops, "ask": not stops, "text": text if single else f"{text[:-1]} for all lots together. Check each one.",
                          **_point(notice, "Estimated value")})

    reasons = []  # one per lot that is closed to the company
    for lot in lots:
        why = None
        if lot.reserved:
            why = {"text": "Reserved for certain bidders.", **_point(notice, "Reserved participation")}
        elif lot.deadline and date.fromisoformat(lot.deadline) < today:
            why = {"text": "The deadline has passed.", **_point(notice, "Deadline for tenders")}
        elif lot.value and not (single and notice.value):
            over, text = _against_limit(lot.value, lot.currency, limit)
            if over is None:
                found.append({"stops": False, "ask": True, "text": text})
            elif over:
                why = {"text": text, **_point(notice, "Estimated value")}
        if why:
            reasons.append(why)
    if reasons and len(reasons) == len(lots):
        found += [{"stops": True, **why} for why in reasons]
    elif reasons:
        found.append({"stops": False, "ask": True, **reasons[0],
                      "text": f"{len(reasons)} of {len(lots)} lots are ruled out. The first: {reasons[0]['text']}"})
    elif notice.deadline and (days := (date.fromisoformat(notice.deadline) - today).days) < 14:
        found.append({"stops": False, "text": f"Only {days} days left to bid.", **_point(notice, "Deadline for tenders")})

    for item in notice.items:
        if "Security clearance required" in item.label:
            found.append({"stops": False, "ask": True, "text": "Needs a security clearance.", **_point(notice, item.label)})
        if "Languages accepted" in item.label:
            accepted = item.text.split(", ")
            if not set(accepted) & set(company["works_in"]):
                found.append({"stops": False, "text": f"The bid must be written in {' or '.join(accepted)}: budget for a translator.",
                              **_point(notice, item.label)})
    return list({f["text"]: f for f in found}.values())


def decide(notice: Notice, reading: Reading, company: dict, today: date) -> dict:
    checks = []
    for name in CHECKS:
        check = getattr(reading, name).model_dump()
        check["name"], check["said"] = name, check["status"]
        check["place"] = find_quote(notice, check["quote"])
        if name in ("turnover", "insurance"):
            check.update(compare(name, check, company) or {})
        if check["status"] != "not_stated" and not check["place"]:
            check["status"] = "unproven"  # a requirement that is not in the notice decides nothing
        checks.append(check)
    found = facts(notice, company, today)
    for blocker in reading.other:
        place = find_quote(notice, blocker.quote)
        text = blocker.condition if place else f"{blocker.condition} (Its quote is not in the notice.)"
        found.append({"stops": False, "ask": True, "text": text, "quote": blocker.quote, "place": place})

    states = {c["status"] for c in checks}
    if "not_met" in states or any(f["stops"] for f in found):
        verdict = "skip"
    elif states & {"check", "unproven"} or any(f.get("ask") for f in found):
        verdict = "ask"
    else:
        verdict = "look"
    return {"verdict": verdict, "summary": reading.summary, "checks": checks, "facts": found}
