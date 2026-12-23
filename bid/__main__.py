"""bid [--port N]          open the page
bid NOTICE [NOTICE ...]  decide on notices: a TED number, a TED link or an XML file
"""
import argparse
import os
import sys
import threading
import webbrowser
from datetime import date
from pathlib import Path

from .decide import decide
from .library import SAVED_ON, company, fetch, number_of, saved
from .notice import parse
from .read import read

VERDICT = {"look": "WORTH A LOOK", "ask": "ASK FIRST", "skip": "SKIP"}
MARK = {"met": "yes  ", "not_met": "NO   ", "check": "ask  ", "unproven": "ask  ", "not_stated": "-    "}


def show(target: str) -> None:
    number, today = number_of(target), date.today()
    if Path(target).is_file():
        notice = parse(Path(target).read_bytes())
        reading = read(notice, company())
    elif number in saved():
        (notice, reading), today = saved()[number], date.fromisoformat(SAVED_ON)
    elif number:
        notice = fetch(number)
        reading = read(notice, company())
    else:
        sys.exit(f"{target} is not a file, a TED link or a TED number such as 898050-2026.")
    result = decide(notice, reading, company(), today)
    print(f"\n{VERDICT[result['verdict']]}: {result['summary']}\n{notice.language}, {notice.country}. {notice.url}")
    for check in result["checks"]:
        print(f"  {MARK[check['status']]}{check['name']}: {check.get('sum') or check['reason']}")
        if check["place"]:
            print(f"       «{check['quote']}»")
    for fact in result["facts"]:
        print(f"  {'NO   ' if fact['stops'] else 'note '}{fact['text']}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="bid", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("notices", nargs="*")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.notices:
        if not any(os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")) and any(
                number_of(n) not in saved() for n in args.notices):
            sys.exit("Reading a new notice needs ANTHROPIC_API_KEY. The saved notices do not.")
        for target in args.notices:
            show(target)
        return
    import uvicorn
    url = f"http://127.0.0.1:{args.port}"
    print(f"Open {url}")
    threading.Timer(1, webbrowser.open, [url]).start()
    uvicorn.run("bid.web:app", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
