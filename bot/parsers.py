"""Turn what visitors type into clean values. No AI is used here.

Each parse function returns a clean value, or None if the input is not valid,
in which case the bot asks again.
"""

import re
from decimal import Decimal

# ---------- Name ----------

def parse_name(text: str) -> str | None:
    """'sam' -> 'Sam'. Names typed in mixed case, such as 'McDonald', are kept."""
    name = " ".join(text.split())
    if not any(c.isalpha() for c in name) or any(c.isdigit() for c in name) or len(name) > 60:
        return None
    return name.title() if name.islower() or name.isupper() else name


# ---------- Budget ----------

MILLION = 1_000_000
THOUSAND = 1_000
UNITS = {
    "m": MILLION, "mn": MILLION, "mil": MILLION, "mill": MILLION, "million": MILLION,
    "k": THOUSAND, "thousand": THOUSAND, "grand": THOUSAND,
}
# Anything smaller is more likely a typo or a missing "k" than a house budget.
SMALLEST_BUDGET = 10_000

# A number such as 1,200,000 or 1.5, then an optional unit such as "m".
BUDGET = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*(million|mill|mil|mn|m|thousand|grand|k)?\b",
    re.IGNORECASE,
)


def parse_budget(text: str) -> int | None:
    """'£1.5m' -> 1500000. For a range, the highest amount is used."""
    amounts = []
    for number, unit in BUDGET.findall(text):
        # Decimal avoids rounding errors: 1.15 * 1000000 is 1149999.99... as a float.
        amount = Decimal(number.replace(",", "")) * UNITS.get(unit.lower(), 1)
        amounts.append(int(amount))

    highest = max(amounts, default=0)
    return highest if highest >= SMALLEST_BUDGET else None


# ---------- Postcode ----------

# A full UK postcode: area and district (GU5), then sector and unit (7AQ).
POSTCODE = re.compile(
    r"\b([A-Z]{1,2}\d[A-Z\d]?)[\s-]*(\d[ABD-HJLNP-UW-Z]{2})\b", re.IGNORECASE
)


def parse_postcode(text: str) -> str | None:
    """'gu57aq' -> 'GU5 7AQ'. A partial postcode such as 'GU5' is not enough."""
    match = POSTCODE.search(text)
    return f"{match[1]} {match[2]}".upper() if match else None


# ---------- Email ----------

# Loose: anything with an @, so that mistyped emails are hidden from Gemini too.
EMAIL_LIKE = re.compile(r"[^\s,;<>()]+@[^\s,;<>()]*[^\s,;<>().!?:]")
# Strict: what we accept as a valid address.
EMAIL = re.compile(r"[\w+-]+(?:\.[\w+-]+)*@[a-z\d-]+(?:\.[a-z\d-]+)*\.[a-z]{2,}", re.IGNORECASE)


def parse_email(text: str) -> str | None:
    """Return the first valid email address in the text, in lower case."""
    for candidate in EMAIL_LIKE.findall(text):
        if EMAIL.fullmatch(candidate):
            return candidate.lower()
    return None


# ---------- Phone ----------

# What may sit between two digits of a phone number: a space, dash, dot or bracket.
GAP = r"(?: {1,2}| ?- ?|\.|\) ?| ?\()?"
# Loose: starts with 0 or + and has 9 or more digits, or is any run of 10 or more.
# Commas are not allowed, so a budget such as 1,200,000 never matches.
PHONE_LIKE = re.compile(
    rf"(?<![\d£])(?:(?:\+|\(?0)(?:{GAP}\d){{8,14}}|\d(?:{GAP}\d){{9,14}})"
)
# Strict: UK landlines and mobiles, written as 0...
UK_PHONE = re.compile(r"0(?:1\d{8,9}|[2378]\d{9})")
# Strict: other countries, written as +...
OTHER_PHONE = re.compile(r"\+[1-9]\d{7,14}")


def parse_phone(text: str) -> str | None:
    """Return the first valid phone number, e.g. '+44 7700 900123' -> '07700900123'."""
    for candidate in PHONE_LIKE.findall(text):
        number = re.sub(r"[^\d+]", "", candidate)
        number = re.sub(r"^00", "+", number)           # 0044... -> +44...
        number = re.sub(r"^\+?440?(?=\d{9})", "0", number)  # +44 or +44(0) -> 0
        number = re.sub(r"^7(?=\d{9}$)", "07", number)  # mobile typed without its 0
        if UK_PHONE.fullmatch(number) or OTHER_PHONE.fullmatch(number):
            return number
    return None


# ---------- Privacy ----------

def hide_contact_details(text: str) -> tuple[str, str | None, str | None]:
    """Return (text that is safe to send to Gemini, phone, email).

    Invalid details are hidden too. They come back as None, but the label stays
    in the text, so the bot can tell that the visitor tried and ask again.
    """
    email = parse_email(text)
    safe_text = EMAIL_LIKE.sub("[EMAIL]", text)  # first, as an email may contain digits
    phone = parse_phone(safe_text)
    safe_text = PHONE_LIKE.sub("[PHONE]", safe_text)
    return safe_text, phone, email
