"""Thousands of random conversations, to look for rule breaks nobody thought of.

Whatever a visitor says, and in whatever order, these things must always be true.
"""

import random

import pytest

from bot import flow
from bot.llm import Understanding
from bot.messages import CALL_BACK, QUESTIONS
from bot.rules import PROPERTIES, SELLER_POSTCODES

CHOICES = {
    "name": ["Sam"],
    "intent": ["buy", "buy", "sell"],
    "home_type": ["new_build", "resale"],
    "has_specific_property": [True, False],
    "property_name": ["Rosemount House", "The Old Rectory", "Aldermoor Place", "apartment 5",
                      "Apartment 5, Aldermoor Place", "apartment", "Hogwarts"],
    "property_asked_about": ["Rosemount House", "Apartment 5, Aldermoor Place"],
    "budget": ["800k", "1m", "1.5m", "5m", "lots"],
    "postcode": ["SW3 3RB", "SW3 5WU", "GU5 5EG", "GU1 9QZ", "GU1 3YD", "KT10 3TQ", "GU5"],
    "wants_more_help": [True, False],
    "side_question": ["What are your fees?"],
    "off_topic": [True],
}


def really_qualifies(form) -> bool:
    """The qualification rules, written a second time and separately from the code."""
    if form["intent"] == "sell":
        return form["postcode"] in SELLER_POSTCODES
    if form["property_id"]:
        return any(p.property_id == form["property_id"] and p.status == "available"
                   for p in PROPERTIES)
    homes = [p for p in PROPERTIES if p.category == form["home_type"]
             and p.postcode == form["postcode"] and p.status == "available"]
    if form["home_type"] == "new_build":
        return form["budget"] >= 1_000_000 and any(p.price <= form["budget"] for p in homes)
    return bool(homes)


@pytest.mark.parametrize("seed", range(20))
def test_rules_hold_in_random_conversations(seed, monkeypatch):
    saved = []
    monkeypatch.setattr(flow.leads, "save_lead", lambda lead, lead_id=None: saved.append(lead) or 1)
    rng = random.Random(seed)

    for _ in range(100):
        form, log = flow.new_form(), []
        for _ in range(15):
            facts = rng.sample(list(CHOICES), rng.choice([0, 1, 1, 1, 2, 3]))
            said = {fact: rng.choice(CHOICES[fact]) for fact in facts}
            phone = rng.choice([None, None, "07700900123"])
            email = rng.choice([None, None, "sam@example.com"])
            saved_before, had_contact = len(saved), (form["phone"], form["email"])
            form, messages = flow.handle_message(form, Understanding(**said), phone, email)
            reply = "\n".join(messages)
            log.append((said, phone, email, form["step"], reply))

            assert reply.strip(), log
            asks_contact = QUESTIONS["E1"] in reply or QUESTIONS["E2"] in reply
            new_contact = (form["phone"], form["email"]) != had_contact
            if asks_contact or new_contact or len(saved) > saved_before:
                assert really_qualifies(form), log
            if CALL_BACK in reply:
                assert len(saved) > saved_before, log
            assert sum(reply.count(q) for q in set(QUESTIONS.values()) if q) <= 1, log
