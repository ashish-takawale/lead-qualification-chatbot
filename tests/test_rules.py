"""These tests use the real CSV files, so they check the rules and the data together."""

import pytest

from bot.rules import (
    NEW_BUILD,
    PROPERTIES,
    RESALE,
    SELLER_POSTCODES,
    check_new_build_budget,
    check_new_build_postcode,
    check_resale_postcode,
    check_seller_postcode,
    find_properties,
)

BIG_BUDGET = 100_000_000


def ids(properties):
    return [p.property_id for p in properties]


def test_all_data_is_loaded():
    assert len(PROPERTIES) == 247
    assert len(SELLER_POSTCODES) == 100


# ---------- Lane A: new-build ----------

@pytest.mark.parametrize("budget, closing", [
    (999_999, "M1"), (1_000_000, None), (1_000_001, None),
])
def test_a2_new_build_needs_one_million(budget, closing):
    assert check_new_build_budget(budget).closing == closing


@pytest.mark.parametrize("postcode", [
    "ZZ1 1ZZ",  # no listings at all
    "GU1 8XW",  # has resale homes, but no new-builds
])
def test_a4_no_new_build_listed_is_m2(postcode):
    assert check_new_build_postcode(postcode, BIG_BUDGET).closing == "M2"


def test_a5_new_builds_listed_but_none_available_is_m3():
    assert check_new_build_postcode("GU5 5EG", BIG_BUDGET).closing == "M3"


def test_a5_budget_limit_is_exact():
    # The cheapest available new-build at SW3 3RB is AR-0002 at £1,230,000.
    assert check_new_build_postcode("SW3 3RB", 1_229_999).closing == "M3"
    assert ids(check_new_build_postcode("SW3 3RB", 1_230_000).matches) == ["AR-0002"]


def test_a6_shows_only_available_homes_within_budget():
    result = check_new_build_postcode("SW3 3RB", 1_500_000)
    assert result.qualified
    assert ids(result.matches) == ["AR-0002", "AR-0001"]  # cheapest first


def test_a6_under_offer_home_is_never_shown():
    # AR-0005 is under offer.
    assert "AR-0005" not in ids(check_new_build_postcode("SW3 3RB", BIG_BUDGET).matches)


# ---------- Lane B: resale ----------

@pytest.mark.parametrize("postcode", [
    "ZZ1 1ZZ",  # no listings at all
    "GU5 7AQ",  # has new-builds, but no resale homes
])
def test_b3_no_resale_listed_is_m2(postcode):
    assert check_resale_postcode(postcode).closing == "M2"


def test_b4_resale_listed_but_none_available_is_m3():
    assert check_resale_postcode("GU1 9QZ").closing == "M3"


def test_b5_shows_resale_matches():
    result = check_resale_postcode("SW3 5WU")
    assert result.qualified
    assert "AR-0008" in ids(result.matches)


@pytest.mark.parametrize("postcode", sorted({p.postcode for p in PROPERTIES}))
def test_matches_always_follow_the_rules(postcode):
    for category, result in [
        (NEW_BUILD, check_new_build_postcode(postcode, 2_000_000)),
        (RESALE, check_resale_postcode(postcode)),
    ]:
        assert len(result.matches) <= 5
        assert result.qualified == bool(result.matches)
        for p in result.matches:
            assert (p.status, p.category, p.postcode) == ("available", category, postcode)
            if category == NEW_BUILD:
                assert p.price <= 2_000_000


# ---------- Lane D: seller ----------

def test_d2_covered_postcode_qualifies_even_without_listings():
    assert check_seller_postcode("GU1 3YD").qualified


def test_d2_uses_the_coverage_list_not_the_listings():
    # We have homes for sale at KT10 3TQ, but do not accept sellers there.
    assert check_seller_postcode("KT10 3TQ").closing == "M2"


# ---------- Lane C: finding a property ----------

@pytest.mark.parametrize("query, expected", [
    ("Rosemount House", ["AR-0008"]),
    ("89 bramerton st", ["AR-0009"]),
    ("apt 2 aldermoor place", ["AR-0002"]),
    ("Old Rectory, Sheen Road", ["AR-0080"]),
    ("the old rectory in Richmond", ["AR-0080"]),
    ("47 Markham Square", ["AR-0042"]),  # also part of five apartments' addresses
])
def test_c2_finds_one_property(query, expected):
    assert ids(find_properties(query)) == expected


@pytest.mark.parametrize("query, expected", [
    ("The Old Rectory", ["AR-0017", "AR-0080"]),
    ("Aldermoor Place", ["AR-0001", "AR-0002", "AR-0003", "AR-0004", "AR-0005"]),
])
def test_c2_returns_every_match_when_unclear(query, expected):
    assert ids(find_properties(query)) == expected


@pytest.mark.parametrize("query", ["", "the", "Buckingham Palace", "9 Bramerton Street"])
def test_c2_not_found(query):
    assert find_properties(query) == []


def test_c2_finds_every_property_by_its_address():
    for p in PROPERTIES:
        assert ids(find_properties(p.address)) == [p.property_id]
