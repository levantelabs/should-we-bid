"""Turn a TED notice (eForms XML) into plain, labelled text in its original language.

Contact fields, e-mail addresses and phone numbers with a prefix are dropped here, before
anything is saved or sent to a model. A name written in the middle of a text can still get through.
Nothing is translated.
"""
from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field

LANGUAGES = {
    "BUL": "Bulgarian", "CES": "Czech", "DAN": "Danish", "DEU": "German", "ELL": "Greek",
    "ENG": "English", "EST": "Estonian", "FIN": "Finnish", "FRA": "French", "GLE": "Irish",
    "HRV": "Croatian", "HUN": "Hungarian", "ISL": "Icelandic", "ITA": "Italian",
    "LAV": "Latvian", "LIT": "Lithuanian", "MKD": "Macedonian", "MLT": "Maltese",
    "NLD": "Dutch", "NOR": "Norwegian", "POL": "Polish", "POR": "Portuguese",
    "RON": "Romanian", "SLK": "Slovak", "SLV": "Slovenian", "SPA": "Spanish", "SWE": "Swedish",
    "TUR": "Turkish",
}

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# "+45 77 42 41 00", "tel. 02 123 45 67": a country code or a phone word, then digits.
PHONE = re.compile(
    r"(?:(?<!\w)\+\d{1,3}[\s().\d/-]{6,}\d"
    r"|(?<!\w)(?:tel|telef\w*|tlf|phone|тел\w*|τηλ\w*|puh|fax|φαξ|факс)\b[.:\s]*[\d(+][\d\s()./-]{5,}\d)",
    re.IGNORECASE,
)
# Hungarian notices end with the names and register numbers of the accredited consultants.
CONSULTANTS = re.compile(r"FAKSZ\s*:.*", re.DOTALL)
REMOVED = "[contact removed]"

MAX_XML = 5_000_000


@dataclass
class Item:
    """One labelled piece of text from the notice."""
    label: str
    text: str


@dataclass
class Lot:
    """What code can check about one lot without reading it."""
    id: str
    value: float | None
    currency: str | None
    deadline: str
    reserved: bool


@dataclass
class Notice:
    id: str
    url: str
    language: str
    country: str
    buyer: str
    title: str
    published: str
    deadline: str
    cpv: list[str]
    value: float | None
    currency: str | None
    criteria_in_notice: bool
    items: list[Item] = field(default_factory=list)
    lots: list[Lot] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(f"{i.label}: {i.text}" for i in self.items)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Notice":
        return cls(**{**data, "items": [Item(**i) for i in data["items"]],
                      "lots": [Lot(**i) for i in data["lots"]]})


def scrub(text: str) -> str:
    """Remove e-mail addresses, phone numbers and consultants, and tidy the whitespace."""
    text = CONSULTANTS.sub(REMOVED, unicodedata.normalize("NFC", text))
    text = PHONE.sub(REMOVED, EMAIL.sub(REMOVED, text))
    return re.sub(r"\s+", " ", text).strip()


def _strip_namespaces(root: ET.Element) -> ET.Element:
    for el in root.iter():
        el.tag = el.tag.rsplit("}", 1)[-1]
    return root


def _texts(el: ET.Element, path: str, lang: str | None = None) -> list[str]:
    """All texts at a path. When a field comes in several languages, keep the notice's own."""
    found = [e for e in el.findall(path) if e.text and e.text.strip()]
    if lang and any(e.get("languageID") == lang for e in found):
        found = [e for e in found if e.get("languageID") in (lang, None)]
    return [scrub(e.text) for e in found]


def _first(el: ET.Element, path: str, lang: str | None = None) -> str:
    return next(iter(_texts(el, path, lang)), "")


def _code(el: ET.Element, tag: str, list_name: str) -> list[str]:
    return [e.text.strip() for e in el.iter(tag) if e.get("listName") == list_name and e.text]


def _amount(el: ET.Element, path: str) -> tuple[float | None, str | None]:
    e = el.find(path)
    if e is None or not e.text:
        return None, None
    return float(e.text), e.get("currencyID")


def _money(value: float, currency: str | None) -> str:
    return f"{value:,.2f}".removesuffix(".00") + f" {currency or ''}".rstrip()


CRITERION_KINDS = {
    "sui-act": "Selection criterion (suitability)",
    "ef-stand": "Selection criterion (economic and financial)",
    "tp-abil": "Selection criterion (technical and professional)",
    "slc-suit-": "Selection criterion (suitability)",
    "slc-stand-": "Selection criterion (economic and financial)",
    "slc-abil-": "Selection criterion (technical and professional)",
}


def _criterion_label(code: str) -> str:
    return next((v for k, v in CRITERION_KINDS.items() if code.startswith(k)), "Selection criterion")


def parse(xml: str | bytes) -> Notice:
    if len(xml) > MAX_XML:
        raise ValueError("This notice is larger than 5 MB; it does not look like a TED notice.")
    head = xml[:2000] if isinstance(xml, str) else xml[:2000].decode("utf-8", "replace")
    if "<!DOCTYPE" in head or "<!ENTITY" in head:
        raise ValueError("Notices with a DOCTYPE are refused.")
    try:
        root = _strip_namespaces(ET.fromstring(xml))
    except ET.ParseError as e:
        raise ValueError(f"This is not a TED notice in XML: {e}") from e
    if root.tag != "ContractNotice":
        raise ValueError(f"This reads contract notices only; this file is a {root.tag}.")

    lang = _first(root, "NoticeLanguageCode") or "ENG"
    publication = _first(root, ".//Publication/NoticePublicationID").lstrip("0")
    project = root.find("ProcurementProject")
    if project is None:
        raise ValueError("This notice says nothing about what is being bought.")
    buyer_id = _first(root, "ContractingParty/Party/PartyIdentification/ID")
    buyer = country = ""
    for org in root.iter("Company"):
        if _first(org, "PartyIdentification/ID") == buyer_id:
            buyer = _first(org, "PartyName/Name", lang)
            country = _first(org, "PostalAddress/Country/IdentificationCode")
    value, currency = _amount(project, "RequestedTenderTotal/EstimatedOverallContractAmount")

    items: list[Item] = []
    seen: set[tuple[str, str]] = set()

    def add(label: str, text: str) -> None:
        if text and (label, text) not in seen:
            seen.add((label, text))
            items.append(Item(label, text))

    title = _first(project, "Name", lang)
    add("Title", title)
    add("Buyer", f"{buyer} ({country})")
    add("Description", _first(project, "Description", lang))
    for note in _texts(project, "Note", lang):
        add("Note", note)
    if value:
        add("Estimated value", _money(value, currency))
    for d in _texts(root, "TenderingProcess/Description", lang):
        add("Procedure", d)
    for lot_limit, name in (("MaximumLotsSubmittedNumeric", "Most lots you can bid for"),
                            ("MaximumLotsAwardedNumeric", "Most lots you can win")):
        add(name, _first(root, f"TenderingTerms/LotDistribution/{lot_limit}"))

    found_lots: list[Lot] = []
    in_notice = False
    lots = [l for l in root.findall("ProcurementProjectLot") if l.find("ID").get("schemeName") == "Lot"]
    for lot in lots or root.findall("ProcurementProjectLot"):
        lot_id = _first(lot, "ID")
        tag = f"{lot_id} · " if len(lots) > 1 else ""
        p, terms, process = lot.find("ProcurementProject"), lot.find("TenderingTerms"), lot.find("TenderingProcess")
        if tag:
            add(f"{tag}Title", _first(p, "Name", lang))
        description = _first(p, "Description", lang)
        if tag or description != _first(project, "Description", lang):
            add(f"{tag}Description", description)
        for note in _texts(p, "Note", lang):
            add(f"{tag}Note", note)
        amount, cur = _amount(p, "RequestedTenderTotal/EstimatedOverallContractAmount")
        if amount and (tag or not value):
            add(f"{tag}Estimated value", _money(amount, cur))
        duration = p.find("PlannedPeriod/DurationMeasure")
        if duration is not None:
            add(f"{tag}Duration", f"{duration.text} {duration.get('unitCode', '').lower()}(s)")
        for o in _texts(p, "ContractExtension/OptionsDescription", lang):
            add(f"{tag}Options", o)
        for o in _texts(p, "ContractExtension/Renewal/Period/Description", lang):
            add(f"{tag}Renewal", o)

        end = _first(process, "TenderSubmissionDeadlinePeriod/EndDate")[:10]
        if end:
            add(f"{tag}Deadline for tenders", f"{end} {_first(process, 'TenderSubmissionDeadlinePeriod/EndTime')[:5]}")
        languages = [LANGUAGES.get(c, c) for c in _texts(terms, "Language/ID")]
        if languages:
            add(f"{tag}Languages accepted in tenders", ", ".join(dict.fromkeys(languages)))
        reserved = set(_code(lot, "TendererRequirementTypeCode", "reserved-procurement")) - {"none"}
        if reserved:
            add(f"{tag}Reserved participation", ", ".join(sorted(reserved)))
        found_lots.append(Lot(lot_id, amount, cur, end, bool(reserved)))
        clearance = _first(terms, "SecurityClearanceTerm/Code")
        if clearance and clearance != "false":
            add(f"{tag}Security clearance required", clearance)
        frameworks = set(_code(lot, "ContractingSystemTypeCode", "framework-agreement")) - {"none"}
        if frameworks:
            add(f"{tag}Framework agreement", ", ".join(sorted(frameworks)))

        sources = _code(lot, "TendererRequirementTypeCode", "selection-criteria-source")
        in_notice = in_notice or "epo-notice" in sources
        for c in lot.iter("SelectionCriteria"):
            kind = _first(c, "TendererRequirementTypeCode")
            for d in _texts(c, "Description", lang):
                add(f"{tag}{_criterion_label(kind)}", d)
        for g in terms.findall("RequiredFinancialGuarantee"):
            if _first(g, "GuaranteeTypeCode") == "true":
                add(f"{tag}Tender guarantee", _first(g, "Description", lang) or "required")
        for legal_form in _texts(terms, "TendererQualificationRequest/CompanyLegalForm", lang):
            add(f"{tag}Legal form", legal_form)
        for d in _texts(terms, "ContractExecutionRequirement/Description", lang):
            add(f"{tag}Contract condition", d)
        for c in terms.iter("SubordinateAwardingCriterion"):
            name, d = _first(c, "Name", lang), _first(c, "Description", lang)
            weight = _first(c, ".//ParameterNumeric")
            body = ": ".join(dict.fromkeys(x for x in (name, d) if x))
            add(f"{tag}Award criterion", body + (f" [weight {weight}]" if weight else ""))

    return Notice(
        id=publication,
        url=f"https://ted.europa.eu/en/notice/-/detail/{publication}",
        language=LANGUAGES.get(lang, lang),
        country=country,
        buyer=buyer,
        title=title,
        published=_first(root, ".//Publication/PublicationDate")[:10],
        deadline=max((l.deadline for l in found_lots), default=""),  # the last chance to bid for something
        cpv=list(dict.fromkeys(_code(root, "ItemClassificationCode", "cpv"))),
        value=value,
        currency=currency,
        criteria_in_notice=in_notice,
        items=items,
        lots=found_lots,
    )
