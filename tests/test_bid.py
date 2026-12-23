from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from bid import web
from bid.decide import compare, decide, euros, find_quote, says_amount
from bid.__main__ import main
from bid.library import company, number_of, out_of_date, saved
from bid.notice import Item, Lot, Notice, parse, scrub
from bid.read import READ, NoReading, Reading, read

TODAY = date(2026, 12, 23)
XML = """<ContractNotice xmlns="urn:x" xmlns:c="urn:y">
<c:NoticeLanguageCode>DEU</c:NoticeLanguageCode>
<c:Publication><c:NoticePublicationID>00123456-2026</c:NoticePublicationID></c:Publication>
<c:ProcurementProject><c:Name languageID="DEU">Neue Webseite</c:Name><c:Name languageID="ENG">New website</c:Name>
<c:Description languageID="DEU">Fragen an max@example.org oder +49 30 1234567</c:Description></c:ProcurementProject>
<c:ProcurementProjectLot><c:ID schemeName="Lot">LOT-0001</c:ID>
<c:TenderingTerms><c:Language><c:ID>DEU</c:ID></c:Language></c:TenderingTerms>
<c:TenderingProcess><c:TenderSubmissionDeadlinePeriod><c:EndDate>2027-01-20+01:00</c:EndDate></c:TenderSubmissionDeadlinePeriod></c:TenderingProcess>
<c:ProcurementProject><c:Name languageID="DEU">Los</c:Name></c:ProcurementProject></c:ProcurementProjectLot></ContractNotice>"""


def notice(*texts, **fields):
    base = dict(id="1-2026", url="", language="German", country="DEU", buyer="", title="", published="", deadline="2027-03-01",
                cpv=[], value=None, currency=None, criteria_in_notice=True)
    return Notice(**{**base, **fields}, items=[Item("Text", t) for t in texts])


def reading(**changes):
    plain = {"status": "not_stated", "requirement": "", "reason": "", "quote": ""}
    money = {**plain, "amount": None, "currency": None, "basis": "not_applicable", "years": None}
    form = {"summary": "", "other": [], "turnover": money, "insurance": money,
            **{k: plain for k in ("work", "references", "certificates", "people")}}
    return Reading(**{**form, **{k: {**form[k], **v} if isinstance(v, dict) else v for k, v in changes.items()}})


def test_parse_keeps_the_original_language_and_drops_contacts():
    n = parse(XML)
    assert (n.id, n.title, n.language, n.deadline) == ("123456-2026", "Neue Webseite", "German", "2027-01-20")
    assert "example.org" not in n.text and "1234567" not in n.text
    assert "Languages accepted in tenders: German" in n.text


@pytest.mark.parametrize("bad", ["not xml", "<Invoice/>", "<ContractNotice/>", '<!DOCTYPE a [<!ENTITY b "c">]><ContractNotice/>'])
def test_parse_refuses_what_is_not_a_notice(bad):
    with pytest.raises(ValueError):
        parse(bad)


def test_scrub_removes_the_hungarian_consultants():
    assert scrub("20) FAKSZ: Dr. Minta Anna 00001") == "20) [contact removed]"
    assert not any("FAKSZ" in n.text for n, _ in saved().values())


def test_scrub_leaves_amounts_and_codes_alone():
    assert scrub("CPV 72000000, 1 500 000,00 EUR, ISO 27001") == "CPV 72000000, 1 500 000,00 EUR, ISO 27001"


def test_quote_may_differ_in_spaces_but_not_in_words():
    n = notice("Mindestumsatz von 500.000 Euro im Jahr")
    assert find_quote(n, "mindestumsatz  von 500.000 Euro") == [0, 0, 30]
    assert find_quote(n, "Mindestumsatz von 600.000 Euro") is None
    assert find_quote(n, "destumsatz von 500.000 Euro") is None  # starts inside a word
    assert find_quote(n, "Euro") is None
    assert find_quote(n, "Mindestumsatz von 50.0000 Euro") is None
    assert find_quote(notice("worth 15 million euros"), "worth 1.5 million euros") is None


@pytest.mark.parametrize("quote,amount,said", [
    ("Mindestumsatz von 500.000 Euro", 500_000, True), ("Mindestumsatz von 500.000 Euro", 5_000_000, False),
    ("1.500.000,00 lei", 1.5e6, True), ("1,500,000.00 lei", 1.5e6, True), ("mindestens 1,5 Mio. EUR", 1.5e6, True),
    ("35.000.000,- Ft", 35e6, True), ("2 000 000 kr", 2e6, True), ("1,5", 1.5e6, False), ("100 % of the budget", 2.9e6, False)])
def test_the_amount_must_be_in_the_quote(quote, amount, said):
    assert says_amount(quote, amount) is said


def test_a_wrong_amount_cannot_rule_out_a_tender():
    r = reading(turnover={"status": "met", "quote": "Mindestumsatz von 500.000 Euro", "amount": 5e6, "currency": "EUR",
                          "basis": "each_year", "years": 3})
    assert decide(notice("Mindestumsatz von 500.000 Euro im Jahr"), r, company(), TODAY)["verdict"] == "ask"


def test_a_currency_without_a_rate_is_asked_about():
    assert decide(notice("x", value=9e8, currency="GBP"), reading(), company(), TODAY)["verdict"] == "ask"


OPEN = Lot("LOT-1", 200_000, "EUR", "2027-03-01", False)


@pytest.mark.parametrize("other,verdict", [
    (Lot("LOT-2", 3e6, "EUR", "2027-03-01", False), "ask"), (Lot("LOT-2", 1, "EUR", "2026-12-01", False), "ask"),
    (Lot("LOT-2", 1, "EUR", "2027-03-01", True), "ask"), (OPEN, "look")])
def test_one_closed_lot_does_not_close_the_tender(other, verdict):
    assert decide(notice("x", value=3.2e6, currency="EUR", lots=[OPEN, other]), reading(), company(), TODAY)["verdict"] == verdict
    if other is not OPEN:
        assert decide(notice("x", lots=[other, other]), reading(), company(), TODAY)["verdict"] == "skip"


def test_a_condition_with_a_false_quote_is_still_shown():
    r = reading(other=[{"condition": "Needs a licence.", "quote": "eine Lizenz ist erforderlich"}])
    result = decide(notice("Eine neue Webseite"), r, company(), TODAY)
    assert result["verdict"] == "ask" and "not in the notice" in result["facts"][0]["text"]


def test_quote_works_beyond_latin_letters():
    assert find_quote(notice("Ο μέσος ετήσιος κύκλος εργασιών"), "ετήσιος κύκλος εργασιών") == [0, 8, 31]


@pytest.mark.parametrize("basis,years,amount,status", [
    ("each_year", 3, 1_500_000, "met"), ("each_year", 3, 1_500_001, "not_met"), ("average", 3, 1_800_000, "met"),
    ("latest_year", 1, 2_100_001, "not_met"), ("sum_of_years", 3, 5_400_000, "met"), ("sum_of_years", 2, 4_000_000, "not_met"),
    ("each_year", 5, 1, "check"),
])
def test_turnover_sums(basis, years, amount, status):
    check = {"status": "check", "quote": str(amount), "amount": amount, "currency": "EUR", "basis": basis, "years": years}
    assert compare("turnover", check, company())["status"] == status


def test_currencies():
    assert euros(425, "PLN") == 100 and euros(1, "XXX") is None and euros(1, "note") is None


def test_code_overrules_the_model_on_money():
    n = notice("Mindestumsatz von 9.000.000 Euro im Jahr")
    r = reading(turnover={"status": "met", "quote": "Mindestumsatz von 9.000.000 Euro", "amount": 9e6, "currency": "EUR",
                          "basis": "each_year", "years": 3})
    assert decide(n, r, company(), TODAY)["verdict"] == "skip"


def test_a_requirement_that_is_not_in_the_notice_cannot_rule_out_a_tender():
    r = reading(certificates={"status": "not_met", "quote": "ISO 14001 ist zwingend erforderlich"})
    result = decide(notice("Eine neue Webseite"), r, company(), TODAY)
    assert result["verdict"] == "ask"
    assert next(c for c in result["checks"] if c["name"] == "certificates")["status"] == "unproven"


def test_size_and_deadline():
    def say(deadline="2027-03-01", **f):
        lots = [Lot("LOT-1", None, None, deadline, False)]
        return decide(notice("x", deadline=deadline, lots=lots, **f), reading(), company(), TODAY)
    assert say(value=1_500_000, currency="EUR")["verdict"] == "look"
    assert say(value=1_500_001, currency="EUR")["verdict"] == "skip"
    assert say(deadline="2026-12-22")["verdict"] == "skip"
    assert say(deadline="2026-12-30")["facts"][0]["text"] == "Only 7 days left to bid."


def test_saved_notices():
    assert len(saved()) == 34
    assert len({n.language for n, _ in saved().values()}) == 15
    for n, r in saved().values():
        assert "@" not in n.text
        for check in decide(n, r, company(), TODAY)["checks"]:
            assert check["place"] or not check["quote"]


@pytest.mark.parametrize("text,number", [
    ("898050-2026", "898050-2026"), ("https://ted.europa.eu/en/notice/-/detail/00898050-2026", "898050-2026"), ("hello", None)])
def test_number_of(text, number):
    assert number_of(text) == number


def fake(reply):
    seen = {}
    return SimpleNamespace(messages=SimpleNamespace(parse=lambda **k: seen.update(k) or reply)), seen


def test_read_sends_the_notice_and_the_company():
    client, seen = fake(SimpleNamespace(stop_reason="end_turn", parsed_output=reading()))
    read(notice("Eine neue Webseite"), company(), client)
    assert seen["system"] == READ and "Eine neue Webseite" in seen["messages"][0]["content"]
    assert company()["name"] in seen["messages"][0]["content"]


def test_read_without_a_result():
    client, _ = fake(SimpleNamespace(stop_reason="refusal", parsed_output=None))
    with pytest.raises(NoReading):
        read(notice("x"), company(), client)


@pytest.fixture
def page(monkeypatch):
    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(web, "added", {})
    return TestClient(web.app, base_url="http://localhost")


FIGURES = {"largest_contract": 1_500_000}


def test_page_recalculates_without_a_model(page):
    verdicts = lambda f: {r["id"]: r["verdict"] for r in page.post("/api/decide", json=f).json()}
    before, after = verdicts(FIGURES), verdicts({"largest_contract": 2_000_000})
    assert [i for i in before if before[i] != after[i]] == ["893988-2026"]
    assert after["893988-2026"] == "look"


def test_page_errors(page):
    assert page.get("/api/notice/1-2026").status_code == 404
    assert page.post("/api/read", json={"notice": "nothing"}).status_code == 422
    assert page.post("/api/read", json={"notice": "111111-2026"}).status_code == 403
    assert page.post("/api/decide", json={"largest_contract": 0}).status_code == 422
    assert page.get("/", headers={"host": "evil.example"}).status_code == 400


def test_page_reads_a_new_notice(page, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(web, "fetch", lambda number: parse(XML))
    monkeypatch.setattr(web, "read", lambda n, c: reading())
    assert page.post("/api/read", json={"notice": "123456-2026"}).json() == {"id": "123456-2026"}
    assert page.post("/api/decide", json=FIGURES).json()[0]["id"] == "123456-2026"


def test_saved_readings_match_the_company():
    assert not out_of_date()


def test_a_reply_cut_short_is_not_a_reading():
    def cut(**_):
        Reading.model_validate_json('{"summary": "x"}')
    with pytest.raises(NoReading):
        read(notice("x"), company(), SimpleNamespace(messages=SimpleNamespace(parse=cut)))


@pytest.mark.parametrize("argv", [["hello"], ["111111-2026"], ["--reread"]])
def test_command_line_says_what_is_wrong(argv, monkeypatch):
    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr("sys.argv", ["bid", *argv])
    with pytest.raises(SystemExit) as stop:
        main()
    assert isinstance(stop.value.code, str)


def test_published_scores_still_hold():
    from evals.run import RESULTS, grade
    for name in ("haiku-5.5", "sonnet-5.6", "opus-5.6"):
        assert (RESULTS / f"{name}.json").exists()
        assert grade(name)["score"]["verdict"] == [24, 24]
