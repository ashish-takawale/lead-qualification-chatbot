"""Property and postcode lookups, and the lead qualification rules. No AI is used here.

Step names such as A2 and D2 match flowchart.png.
"""

import csv
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"

MIN_NEW_BUILD_BUDGET = 1_000_000
MAX_MATCHES_SHOWN = 5

NEW_BUILD = "new_build"
RESALE = "resale"


# ---------- Data ----------

@dataclass(frozen=True)
class Property:
    property_id: str
    name: str
    address: str
    town: str
    postcode: str
    category: str  # NEW_BUILD or RESALE
    property_type: str
    bedrooms: int
    bathrooms: int
    price: int
    status: str  # available, under_offer or sold
    description: str
    branch: str

    @property
    def is_available(self) -> bool:
        return self.status == "available"  # under_offer counts as not available


def _read_csv(filename: str) -> list[dict]:
    with open(DATA_DIR / filename, encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def _load_properties() -> list[Property]:
    return [
        Property(
            property_id=row["property_id"],
            name=row["property_name"],
            address=row["address"],
            town=row["town"],
            postcode=row["postcode"],
            category=row["listing_category"],
            property_type=row["property_type"],
            bedrooms=int(row["bedrooms"]),
            bathrooms=int(row["bathrooms"]),
            price=int(row["price_gbp"]),
            status=row["status"],
            description=row["description"],
            branch=row["branch"],
        )
        for row in _read_csv("properties_for_buyers.csv")
    ]


# The files are small, so they are read once and kept in memory.
PROPERTIES = _load_properties()
SELLER_POSTCODES = {row["postcode"] for row in _read_csv("seller_coverage.csv")}


# ---------- Qualification rules ----------

@dataclass(frozen=True)
class CheckResult:
    """closing is None when the visitor qualifies, otherwise 'M1', 'M2' or 'M3'."""

    closing: str | None = None
    matches: list[Property] = field(default_factory=list)

    @property
    def qualified(self) -> bool:
        return self.closing is None


def check_new_build_budget(budget: int) -> CheckResult:
    """A2 and C6: new-build buyers need at least £1,000,000."""
    return CheckResult(closing=None if budget >= MIN_NEW_BUILD_BUDGET else "M1")


def check_new_build_postcode(postcode: str, budget: int) -> CheckResult:
    """A4 to A6: new-builds at this postcode, available and within budget."""
    return _check_buyer_postcode(NEW_BUILD, postcode, max_price=budget)


def check_resale_postcode(postcode: str) -> CheckResult:
    """B3 to B5: resale homes at this postcode. Budget is never used as a filter."""
    return _check_buyer_postcode(RESALE, postcode)


def check_seller_postcode(postcode: str) -> CheckResult:
    """D2: the postcode must be in the seller coverage list."""
    return CheckResult(closing=None if postcode in SELLER_POSTCODES else "M2")


def _check_buyer_postcode(
    category: str, postcode: str, max_price: int | None = None
) -> CheckResult:
    listed = [p for p in PROPERTIES if p.category == category and p.postcode == postcode]
    if not listed:
        return CheckResult(closing="M2")  # nothing listed here, whatever its status

    matches = [
        p for p in listed
        if p.is_available and (max_price is None or p.price <= max_price)
    ]
    if not matches:
        return CheckResult(closing="M3")  # listed here, but nothing suitable

    matches.sort(key=lambda p: p.price)  # cheapest first
    return CheckResult(matches=matches[:MAX_MATCHES_SHOWN])


# ---------- Finding a specific property (lane C and side questions) ----------

SHORT_FORMS = {"st": "street", "rd": "road", "apt": "apartment"}
FILLER_WORDS = {"the", "a", "an", "at", "in", "on", "of"}


@lru_cache(maxsize=2000)  # the same property names are read in every search
def _words(text: str) -> tuple[str, ...]:
    """'Apt 2, King's Rd' -> ('apartment', '2', 'kings', 'road')"""
    text = re.sub(r"['’]", "", text.lower())
    words = re.findall(r"[a-z0-9]+", text)
    return tuple(SHORT_FORMS.get(w, w) for w in words if w not in FILLER_WORDS)


def find_properties(query: str, among: list[Property] = PROPERTIES) -> list[Property]:
    """C2: find properties by name or address, whatever their status.

    Returns an empty list if nothing is found, or several if the query is unclear.
    Pass among to search only within a list already shown to the visitor.
    """
    query_words = _words(query)
    if not query_words:
        return []

    # 1. The exact name or address. "47 Markham Square" is a house, but is also
    #    part of the address of five apartments, so an exact match must win.
    found = [p for p in among if query_words in (_words(p.name), _words(p.address))]
    if found:
        return found

    # 2. The words together and in order. The spaces at each end stop
    #    "9 Bramerton Street" from matching "89 Bramerton Street".
    phrase = f" {' '.join(query_words)} "
    found = [
        p for p in among
        if phrase in f" {' '.join(_words(p.name))} "
        or phrase in f" {' '.join(_words(p.address))} "
    ]
    if found:
        return found

    # 3. The words in any order, e.g. "Old Rectory, Richmond".
    return [
        p for p in among
        if set(query_words) <= set(_words(f"{p.name} {p.address} {p.town} {p.postcode}"))
    ]
