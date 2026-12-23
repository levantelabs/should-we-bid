"""The saved notices, their saved readings, and the way to a new one."""
import hashlib
import json
import re
import urllib.request
from functools import cache
from pathlib import Path

from .notice import MAX_XML, Notice, parse
from .read import Reading, read

DATA = Path(__file__).resolve().parent.parent / "data"
SAVED_ON = "2026-12-23"  # the saved notices are judged as of this day; by now their deadlines have passed


@cache
def company() -> dict:
    return json.loads((DATA / "company.json").read_text(encoding="utf-8"))


def fingerprint() -> str:
    """Changes when the company does: a reading is only good for the company it was made for."""
    return hashlib.sha256(json.dumps(company(), sort_keys=True).encode()).hexdigest()[:12]


@cache
def _readings() -> dict:
    return json.loads((DATA / "readings.json").read_text(encoding="utf-8"))


def out_of_date() -> bool:
    return _readings()["company"] != fingerprint()


def reread() -> None:
    """Read the saved notices again for the company as it is now."""
    done = {}
    for number, (notice, _) in saved().items():
        print(f"Reading {number}, {notice.language}")
        done[number] = read(notice, company()).model_dump()
    (DATA / "readings.json").write_text(
        json.dumps({"company": fingerprint(), "readings": done}, indent=1, ensure_ascii=False), encoding="utf-8")


@cache
def saved() -> dict[str, tuple[Notice, Reading]]:
    readings = _readings()["readings"]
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
