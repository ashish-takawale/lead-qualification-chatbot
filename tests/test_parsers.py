import pytest

from bot.parsers import (
    hide_contact_details,
    parse_budget,
    parse_email,
    parse_name,
    parse_phone,
    parse_postcode,
)
from bot.rules import PROPERTIES, SELLER_POSTCODES


@pytest.mark.parametrize("text, expected", [
    ("sam", "Sam"),
    (" SAM  JONES ", "Sam Jones"),
    ("Ronald McDonald", "Ronald McDonald"),
    ("José", "José"),
    ("", None),
    ("12345", None),
    ("x" * 61, None),
])
def test_name(text, expected):
    assert parse_name(text) == expected


@pytest.mark.parametrize("text, expected", [
    # Examples from the brief
    ("£1.5m", 1_500_000),
    ("1,200,000", 1_200_000),
    ("1.2 million", 1_200_000),
    ("950k", 950_000),
    # Other ways people type it
    ("about 1.5 mil", 1_500_000),
    ("£1M", 1_000_000),
    ("1500000", 1_500_000),
    ("900 thousand", 900_000),
    ("My budget is £750,000.", 750_000),
    ("1.15m", 1_150_000),
    ("£999,999", 999_999),
    # The highest amount is used
    ("£1m to £1.5m", 1_500_000),
    ("between 1 and 1.5 million", 1_500_000),
    ("a 3 bed for 1.2m in gu5 7aq", 1_200_000),
])
def test_budget(text, expected):
    assert parse_budget(text) == expected


@pytest.mark.parametrize("text", ["", "not sure", "1.5", "500", "0", "GU5 7AQ", "3 bedrooms"])
def test_unclear_budget_is_rejected(text):
    assert parse_budget(text) is None


@pytest.mark.parametrize("text", [
    "GU5 7AQ", "gu5 7aq", "gu57aq", "  Gu5   7aQ ", "GU5-7AQ", "It's gu5 7aq, thanks",
])
def test_postcode_in_any_style(text):
    assert parse_postcode(text) == "GU5 7AQ"


@pytest.mark.parametrize("text", ["", "GU5", "Guildford", "12345", "GU5 7A", "1.5m", "GUU5 7AQ"])
def test_invalid_postcode_is_rejected(text):
    assert parse_postcode(text) is None


def test_every_postcode_in_the_data_is_understood():
    for postcode in SELLER_POSTCODES | {p.postcode for p in PROPERTIES}:
        assert parse_postcode(postcode.lower().replace(" ", "")) == postcode


@pytest.mark.parametrize("text, expected", [
    ("07700 900123", "07700900123"),
    ("07700-900-123", "07700900123"),
    ("+44 7700 900123", "07700900123"),
    ("+44 (0)7700 900123", "07700900123"),
    ("0044 7700 900123", "07700900123"),
    ("447700900123", "07700900123"),
    ("7700 900123", "07700900123"),
    ("(020) 7946 0100", "02079460100"),
    ("call me on 07700 900123. 2 bedrooms please", "07700900123"),
    ("+1 202 555 0143", "+12025550143"),
])
def test_phone(text, expected):
    assert parse_phone(text) == expected


@pytest.mark.parametrize("text", [
    "", "12345", "07700 90012", "07700 9001234", "no thanks", "1,200,000", "£1500000",
])
def test_invalid_phone_is_rejected(text):
    assert parse_phone(text) is None


@pytest.mark.parametrize("text, expected", [
    ("sam@example.com", "sam@example.com"),
    ("It's Sam.Jones+home@Example.co.uk.", "sam.jones+home@example.co.uk"),
])
def test_email(text, expected):
    assert parse_email(text) == expected


@pytest.mark.parametrize("text", ["", "sam", "sam@example", "@example.com", "sam@@example.com", "a..b@example.com"])
def test_invalid_email_is_rejected(text):
    assert parse_email(text) is None


def test_contact_details_are_hidden():
    text = "It's 07700 900123 or sam@example.com. Do you charge buyers?"
    assert hide_contact_details(text) == (
        "It's [PHONE] or [EMAIL]. Do you charge buyers?",
        "07700900123",
        "sam@example.com",
    )


def test_invalid_contact_details_are_hidden_too():
    assert hide_contact_details("07700 90012") == ("[PHONE]", None, None)
    assert hide_contact_details("sam@example") == ("[EMAIL]", None, None)


@pytest.mark.parametrize("text", [
    "1,200,000", "£1.5m", "£1500000", "1200000", "950k", "£1m to £1.5m",
    "gu5 7aq", "89 Bramerton Street", "AR-0017",
])
def test_other_details_are_not_hidden(text):
    assert hide_contact_details(text) == (text, None, None)
