"""The page. The saved notices need nothing; reading a new one needs an Anthropic key."""
import logging
import os
import urllib.error
from datetime import date
from pathlib import Path

import anthropic
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .decide import decide
from .library import SAVED_ON, company, fetch, number_of, saved
from .notice import Notice
from .read import NoReading, Reading, read

app = FastAPI(title="Should We Bid?")
# Without this, a web page could point its own domain at this computer and spend your API credit.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
PAGE = Path(__file__).with_name("page.html")
log = logging.getLogger("bid")
added: dict[str, tuple[Notice, Reading]] = {}  # notices read since the server started


class Figures(BaseModel):
    """The numbers of the company that the page lets you change."""
    turnover: float = Field(ge=0, le=1e12)
    largest_contract: float = Field(ge=0, le=1e12)
    insurance: float = Field(ge=0, le=1e12)


class Ask(BaseModel):
    notice: str = Field(min_length=6, max_length=300)


@app.exception_handler(RequestValidationError)
def not_valid(request, error):
    return JSONResponse({"detail": "That is not a number or a notice this page can use."}, 422)


def has_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def with_figures(figures: Figures) -> dict:
    changed = dict(company())
    latest = max(changed["turnover_eur"])
    changed["turnover_eur"] = {**changed["turnover_eur"], latest: figures.turnover}
    changed["largest_contract_eur"], changed["liability_insurance_eur"] = figures.largest_contract, figures.insurance
    return changed


def row(notice: Notice, reading: Reading, who: dict, today: date) -> dict:
    head = {k: getattr(notice, k) for k in ("id", "url", "language", "country", "buyer", "title", "deadline", "value", "currency")}
    return {**head, **decide(notice, reading, who, today)}


@app.get("/")
def page():
    return FileResponse(PAGE)


@app.get("/api/start")
def start():
    return {"can_read": has_key(), "company": company(), "saved_on": SAVED_ON}


@app.post("/api/decide")
def decide_all(figures: Figures):
    who = with_figures(figures)
    rows = [row(n, r, who, date.fromisoformat(SAVED_ON)) for n, r in saved().values()]
    return [row(n, r, who, date.today()) for n, r in added.values()] + rows


@app.get("/api/notice/{number}")
def text(number: str):
    found = added.get(number) or saved().get(number)
    if not found:
        raise HTTPException(404, "That notice is not here.")
    return found[0].to_dict()


@app.post("/api/read")
def read_new(body: Ask):
    number = number_of(body.notice)
    if not number:
        raise HTTPException(422, "Paste a TED link or a number such as 898050-2026.")
    if number in saved() or number in added:
        return {"id": number}
    if not has_key():
        raise HTTPException(403, "Reading a new notice needs an Anthropic API key. The saved ones do not.")
    try:
        notice = fetch(number)
        added[number] = (notice, read(notice, company()))
        return {"id": number}
    except ValueError as error:
        raise HTTPException(422, str(error))
    except urllib.error.HTTPError as error:
        raise HTTPException(502, f"TED has no notice {number}." if error.code == 404 else "TED did not send the notice. Try again.")
    except OSError:
        raise HTTPException(502, "TED could not be reached. Try again.")
    except NoReading as error:
        raise HTTPException(502, str(error))
    except anthropic.AuthenticationError:
        raise HTTPException(502, "Anthropic did not accept the key.")
    except anthropic.APIError as error:
        log.warning("Claude call failed: %s", error)
        raise HTTPException(502, "Claude could not be reached. Try again.")
