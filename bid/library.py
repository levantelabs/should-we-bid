"""The saved notices, their saved readings, and the way to a new one."""
import json
import re
import urllib.request
from functools import cache
from pathlib import Path

from .notice import MAX_XML, Notice, parse
from .read import Reading

DATA = Path(__file__).resolve().parent.parent / "data"
SAVED_ON = "2026-12-23"  # the saved notices are judged as of this day; by now their deadlines have passed


@cache
def company() -> dict:
    return json.loads((DATA / "company.json").read_text(encoding="utf-8"))


@cache
def saved() -> dict[str, tuple[Notice, Reading]]:
    readings = json.loads((DATA / "readings.json").read_text(encoding="utf-8"))
    return {number: (Notice.from_dict(json.loads((DATA / "notices" / f"{number}.json").read_text(encoding="utf-8"))),
                     Reading(**reading)) for number, reading in readings.items()}


def number_of(text: str) -> str | None:
    """The notice number in "898050-2026" or in a TED link."""
    found = re.search(r"(?<!\d)0*(\d{1,8}-20\d\d)(?!\d)", text)
    return found[1] if found else None


def fetch(number: str) -> Notice:
    """Download a notice from TED, where every notice is public."""
    request = urllib.request.Request(f"https://ted.europa.eu/en/notice/{number}/xml", headers={"User-Agent": "should-we-bid"})
    with urllib.request.urlopen(request, timeout=30) as reply:
        return parse(reply.read(MAX_XML + 1))
