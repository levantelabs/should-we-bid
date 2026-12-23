"""bid [--port N]          open the page
bid NOTICE [NOTICE ...]  decide on notices: a TED number, a TED link or an XML file
bid --reread              read the saved notices again, after you change data/company.json
"""
import argparse
import os
import sys
import threading
import webbrowser
from datetime import date
from pathlib import Path

from .decide import decide
from .library import SAVED_ON, company, fetch, number_of, out_of_date, reread, saved
from .notice import parse
from .read import NoReading, read

VERDICT = {"look": "WORTH A LOOK", "ask": "ASK FIRST", "skip": "SKIP"}
MARK = {"met": "yes  ", "not_met": "NO   ", "check": "ask  ", "unproven": "ask  ", "not_stated": "-    "}


def need_key() -> None:
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        raise ValueError("Reading a notice needs ANTHROPIC_API_KEY. The saved notices do not.")


def show(target: str) -> None:
    number, today = number_of(target), date.today()
    if Path(target).is_file():
        notice = parse(Path(target).read_bytes())
        need_key()
        reading = read(notice, company())
    elif number in saved():
        (notice, reading), today = saved()[number], date.fromisoformat(SAVED_ON)
    elif number:
        need_key()
        notice = fetch(number)
        reading = read(notice, company())
    else:
        raise ValueError(f"{target} is not a file, a TED link or a TED number such as 898050-2026.")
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
    parser.add_argument("--reread", action="store_true")
    args = parser.parse_args()
    import anthropic
    try:
        if args.reread:
            need_key()
            reread()
            return
        if out_of_date():
            print("data/company.json has changed since the saved notices were read. Run bid --reread.", file=sys.stderr)
        for target in args.notices:
            show(target)
        if args.notices:
            return
    except (ValueError, NoReading, anthropic.APIError) as error:
        sys.exit(str(error))
    except OSError as error:
        sys.exit(f"The notice could not be opened: {error}")
    import uvicorn
    url = f"http://127.0.0.1:{args.port}"
    print(f"Open {url}")
    threading.Timer(1, webbrowser.open, [url]).start()
    uvicorn.run("bid.web:app", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
