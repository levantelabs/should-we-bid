"""Measure the readings. See evals/README.md for what the numbers do and do not show.

python -m evals.run prompts FOLDER     write one file per notice with what the model is asked
python -m evals.run api NAME           read every notice through the API (needs a key, costs money)
python -m evals.run grade [NAME ...]   mark the saved readings
python -m evals.run repeat             mark the readings repeated with the answer key off the disk
"""
import json
import sys
from datetime import date
from pathlib import Path

from bid.decide import CHECKS, decide
from bid.notice import Notice
from bid.read import READ, Reading, prompt, read

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
RESULTS = HERE / "results"
TODAY = date(2026, 12, 23)
KEY = json.loads((HERE / "key.json").read_text(encoding="utf-8"))["notices"]
COMPANY = json.loads((DATA / "company.json").read_text(encoding="utf-8"))


def notice(number: str) -> Notice:
    return Notice.from_dict(json.loads((DATA / "notices" / f"{number}.json").read_text(encoding="utf-8")))


def side(verdict: str) -> str:
    return "skip" if verdict == "skip" else "go"


def grade(name: str, which: str = "test", folder: Path = RESULTS) -> dict:
    readings = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
    tally = {k: [0, 0] for k in ("verdict", "missed", "wasted", "checks", "firm", "invented", "quotes", *CHECKS)}
    misses, by_language = [], {}

    def mark(key, hit):
        tally[key][0] += bool(hit)
        tally[key][1] += 1

    for number, key in KEY.items():
        if key["set"] != which or number not in readings:
            continue
        n = notice(number)
        result = decide(n, Reading(**readings[number]), COMPANY, TODAY)
        if key["verdict"]:
            got = side(result["verdict"])
            mark("verdict", got == key["verdict"])
            mark("missed" if key["verdict"] == "go" else "wasted", got != key["verdict"])
            if got != key["verdict"]:
                misses.append(f"{number} {n.language}: said {got}, should be {key['verdict']}")
        for check in result["checks"]:
            accepted = key["checks"][check["name"]]
            good = check["status"] in accepted
            mark("checks", good)
            mark(check["name"], good)
            by_language.setdefault(n.language, [0, 0])[0] += good
            by_language[n.language][1] += 1
            if len(accepted) == 1:
                mark("firm", good)
            if accepted == ["not_stated"]:
                mark("invented", check["said"] in ("met", "not_met"))
            if check["quote"].strip():
                mark("quotes", not check["place"])
            if not good:
                misses.append(f"{number} {n.language} {check['name']}: {check['status']}, key {accepted}: {check['reason']}")
    return {"score": tally, "by_language": by_language, "misses": misses}


def baselines(which: str = "test") -> dict:
    scored = [(notice(i), k["verdict"]) for i, k in KEY.items() if k["set"] == which and k["verdict"]]
    codes = ["go" if n.cpv[0][:2] in ("72", "48") else "skip" for n, _ in scored]
    out = {}
    for name, said in (("subject codes", codes), ("skip everything", ["skip"] * len(scored))):
        pairs = [(s, v) for s, (_, v) in zip(said, scored)]
        out[name] = {"verdict": [sum(s == v for s, v in pairs), len(pairs)],
                     "missed": [sum(s == "skip" for s, v in pairs if v == "go"), sum(v == "go" for _, v in pairs)],
                     "wasted": [sum(s == "go" for s, v in pairs if v == "skip"), sum(v == "skip" for _, v in pairs)]}
    return out


NAMES = {"verdict": "right verdict", "missed": "skipped, but could be won", "wasted": "chased, but cannot be won",
         "checks": "checks right", "firm": "checks right, single answer", "invented": "invented requirements",
         "quotes": "quotes not in the notice"}


def main(argv: list[str]):
    command, names = (argv or ["grade"])[0], argv[1:]
    if command == "prompts":
        folder = Path(names[0])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "form.md").write_text(
            READ + "\n\nJSON schema of your reading:\n" + json.dumps(Reading.model_json_schema()), encoding="utf-8")
        for number in KEY:
            (folder / f"{number}.txt").write_text(prompt(notice(number), COMPANY), encoding="utf-8")
    elif command == "api":
        RESULTS.mkdir(exist_ok=True)
        done = {number: read(notice(number), COMPANY).model_dump() for number in KEY}
        (RESULTS / f"{names[0]}.json").write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
    elif command == "grade":
        for name, score in baselines().items():
            print(f"\n{name}")
            for k, (hit, total) in score.items():
                print(f"  {NAMES[k]:30} {hit}/{total}")
        for name in names or sorted(p.stem for p in RESULTS.glob("*.json")):
            result = grade(name)
            print(f"\n{name}")
            for k, (hit, total) in result["score"].items():
                print(f"  {NAMES.get(k, '  ' + k):30} {hit}/{total}")
            print("  by language:", ", ".join(f"{k} {a}/{b}" for k, (a, b) in sorted(result["by_language"].items())))
            for miss in result["misses"]:
                print("   -", miss)
    elif command == "repeat":
        for path in sorted((HERE / "repeat").glob("*.json")):
            score = grade(path.stem, folder=path.parent)["score"]
            print(path.stem, ", ".join(f"{NAMES[k]} {score[k][0]}/{score[k][1]}" for k in ("verdict", "checks", "quotes")))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
