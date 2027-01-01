"""The conversation flow from flowchart.png. No AI is used here.

The bot keeps a form about the visitor. For each message it does two things:
  1. update_form:   write down what the visitor said
  2. next_messages: go through the flowchart from the top and stop at the first
                    question that the form does not answer yet
Because the form is checked from the top each time, answered questions are skipped
but every qualification check still runs.
"""

from bot import leads
from bot.llm import Understanding
from bot.messages import (
    ASK_AGAIN, CALL_BACK, CLOSINGS, GONE, GOODBYE, NOT_FOUND, NOT_SAVED, QUESTIONS,
)
from bot.parsers import parse_budget, parse_name, parse_postcode
from bot.rules import (
    NEW_BUILD,
    PROPERTIES,
    Property,
    check_new_build_budget,
    check_new_build_postcode,
    check_resale_postcode,
    check_seller_postcode,
    find_properties,
)

LANE_C_QUESTIONS = ("C1", "C2_AGAIN", "C2_WHICH")
MAX_CHOICES_LISTED = 5
PROPERTY_BY_ID = {p.property_id: p for p in PROPERTIES}

# The part of the form that is cleared when a new journey starts.
EMPTY_JOURNEY = {
    "intent": None,              # "buy" or "sell"
    "has_specific_property": None,
    "property_search": None,     # the name or address to look up next
    "property_choices": [],      # ids, when several properties match
    "times_not_found": 0,
    "property_id": None,         # the property they chose, if it is available
    "home_type": None,           # "new_build" or "resale"
    "budget": None,
    "postcode": None,
    "qualified": False,
    "lead_id": None,             # set once the lead is saved
}


def new_form() -> dict:
    return {
        "step": "HOME",          # the question the bot asked last
        "stage": "journey",      # "journey", "more_help" (E3), "reassist" or "ended"
        "name": None,
        "name_asked": False,
        "phone": None,
        "email": None,
        **EMPTY_JOURNEY,
    }


def handle_message(
    form: dict, said: Understanding, phone: str | None = None, email: str | None = None
) -> tuple[dict, list[str]]:
    """Return the updated form and what the bot should say, ending with the next question."""
    before = form
    form = dict(form)
    update_form(form, said, phone, email)
    messages = next_messages(form)

    nothing_useful = form == before and not _is_aside(said)
    if nothing_useful and len(messages) == 1 and form["step"] in ASK_AGAIN:
        messages.insert(0, ASK_AGAIN[form["step"]])
    return form, messages


def _is_aside(said: Understanding) -> bool:
    return bool(said.side_question) or said.off_topic


# ---------- 1. Update the form ----------

def update_form(form: dict, said: Understanding, phone: str | None, email: str | None) -> None:
    was_qualified = form["qualified"]
    budget = parse_budget(said.budget or "")
    postcode = parse_postcode(said.postcode or "")
    selling = said.intent == "sell" or (form["intent"] == "sell" and said.intent is None)
    property_name = said.property_name
    if form["step"] == "HOME" and not property_name:
        # Asking about a property in the first message goes straight to lane C.
        # Later on, it is just a side question.
        property_name = said.property_asked_about
    if selling:
        property_name = None

    _update_name(form, said)

    # After a closing message or "anything else?", decide whether to carry on.
    conversation_was_over = form["stage"] != "journey"
    if conversation_was_over:
        new_details = budget or postcode or said.home_type
        new_contact = was_qualified and (phone or email)
        if said.intent or property_name:
            _start_new_journey(form)
        elif new_details or new_contact:
            form["stage"] = "journey"  # same journey, with something changed
        else:
            _handle_more_help_reply(form, said)
            return

    # Buy or sell, including a change of mind.
    if said.intent and form["intent"] and said.intent != form["intent"]:
        _start_new_journey(form)
    form["intent"] = said.intent or form["intent"] or ("buy" if property_name else None)

    _update_property(form, said, property_name, other_details=bool(budget or postcode))

    if said.home_type and said.home_type != form["home_type"]:
        form["home_type"] = said.home_type
        _forget_property(form)
        _needs_checking_again(form)

    if budget and budget != form["budget"]:
        form["budget"] = budget
        # Budget only affects new-build searches. Otherwise it is just recorded.
        if form["home_type"] == NEW_BUILD and not form["property_id"]:
            _needs_checking_again(form)

    if postcode and postcode != form["postcode"]:
        form["postcode"] = postcode
        if conversation_was_over:
            _forget_property(form)  # "What about SW3 3RB?" is a new search
        if not form["property_id"]:
            _needs_checking_again(form)

    # Contact details are kept only if the visitor had already qualified.
    if was_qualified and form["qualified"]:
        form["phone"] = phone or form["phone"]
        form["email"] = email or form["email"]


def _update_name(form: dict, said: Understanding) -> None:
    if form["name"] is None:
        form["name"] = parse_name(said.name or "")
    if form["step"] == "NAME" and not _is_aside(said):
        form["name_asked"] = True  # asked once, so carry on even without a name


def _handle_more_help_reply(form: dict, said: Understanding) -> None:
    if _is_aside(said):
        if form["stage"] == "ended":
            form["stage"] = "more_help"
    elif said.wants_more_help is False:
        form["stage"] = "ended"
    elif said.wants_more_help and form["stage"] != "reassist":
        _start_new_journey(form)
        form["stage"] = "reassist"
    elif form["stage"] != "more_help":
        _start_new_journey(form)  # unclear, so ask "buy or sell?"


def _update_property(
    form: dict, said: Understanding, property_name: str | None, other_details: bool
) -> None:
    in_lane_c = form["step"] in LANE_C_QUESTIONS and form["has_specific_property"]

    if property_name:
        found_ids = [p.property_id for p in find_properties(property_name)]
        if form["property_id"] and form["property_id"] in found_ids:
            return  # still talking about the same property
        if not in_lane_c:
            _forget_property(form)
        form["has_specific_property"] = True
        form["property_search"] = property_name
        form["property_id"] = None
        _needs_checking_again(form)
    elif in_lane_c:
        if said.has_specific_property is False or said.home_type:
            _forget_property(form)  # "No, just any new-build"
        elif not other_details and not _is_aside(said):
            form["property_search"] = ""  # no name given, so this counts as not found
    elif form["has_specific_property"] is None and said.has_specific_property is not None:
        form["has_specific_property"] = said.has_specific_property


def _forget_property(form: dict) -> None:
    """Continue as a general buyer. Does nothing if no property was being discussed."""
    if form["has_specific_property"]:
        form.update(
            has_specific_property=False,
            property_search=None,
            property_choices=[],
            times_not_found=0,
            property_id=None,
        )


def _needs_checking_again(form: dict) -> None:
    form["qualified"] = False
    form["lead_id"] = None


def _start_new_journey(form: dict) -> None:
    """Keep the name and contact details, and clear everything else."""
    form.update(EMPTY_JOURNEY, stage="journey")


# ---------- 2. Choose what to say next ----------

def _ask(form: dict, step: str, *first: str) -> list[str]:
    form["step"] = step
    return [*first, QUESTIONS[step]]


def _close(form: dict, message: str) -> list[str]:
    form["step"] = "END"
    form["stage"] = "ended"
    return [message]


def next_messages(form: dict) -> list[str]:
    if form["stage"] == "more_help":
        return _ask(form, "E3")
    if form["stage"] == "reassist":
        return _ask(form, "REASSIST")
    if form["stage"] == "ended":
        return _close(form, GOODBYE)

    # Start
    if not form["name"] and not form["name_asked"]:
        return _ask(form, "NAME")
    thanks = [f"Thanks, {form['name']}."] if form["name"] and form["step"] == "NAME" else []
    return thanks + _journey(form)


def _journey(form: dict) -> list[str]:
    if form["qualified"]:
        return _lane_e(form)
    if form["intent"] is None:
        return _ask(form, "BUY_OR_SELL")
    if form["intent"] == "sell":
        return _lane_d(form)
    if form["has_specific_property"] is None:
        return _ask(form, "SPECIFIC")
    if form["has_specific_property"]:
        return _lane_c(form)
    return _general_buyer(form)


def _general_buyer(form: dict) -> list[str]:
    if form["home_type"] is None:
        return _ask(form, "HOME_TYPE")
    return _lane_a(form) if form["home_type"] == NEW_BUILD else _lane_b(form)


def _lane_a(form: dict) -> list[str]:
    """New-build buyer."""
    if form["budget"] is None:
        return _ask(form, "A1")
    budget_check = check_new_build_budget(form["budget"])  # A2
    if not budget_check.qualified:
        return _close(form, CLOSINGS[budget_check.closing])
    if form["postcode"] is None:
        return _ask(form, "A3")
    return _show_matches(form, check_new_build_postcode(form["postcode"], form["budget"]))


def _lane_b(form: dict) -> list[str]:
    """Resale buyer. The budget is recorded but never checked."""
    if form["budget"] is None:
        return _ask(form, "B1")
    if form["postcode"] is None:
        return _ask(form, "B2")
    return _show_matches(form, check_resale_postcode(form["postcode"]))


def _show_matches(form: dict, check) -> list[str]:
    """A4 to A6, and B3 to B5."""
    if not check.qualified:
        return _close(form, CLOSINGS[check.closing])
    form["qualified"] = True
    homes = "\n".join(f"- {p.name}: {_bedrooms(p)}, £{p.price:,}" for p in check.matches)
    return [f"{_to_visitor(form, 'Good news')}! These homes are available at {form['postcode']}:\n{homes}", *_lane_e(form)]


def _lane_c(form: dict) -> list[str]:
    """Buyer with a specific property."""
    search = form["property_search"]
    form["property_search"] = None

    if search is None:  # nothing to look up yet, or returning from a side question
        if form["property_choices"]:
            return _ask_which(form)
        return _ask(form, "C2_AGAIN" if form["times_not_found"] else "C1")

    # C2. If a list was just shown, the visitor is probably choosing from it.
    choices = [PROPERTY_BY_ID[i] for i in form["property_choices"]]
    found = find_properties(search, among=choices) or find_properties(search)

    if not found:
        form["property_choices"] = []
        form["times_not_found"] += 1
        if form["times_not_found"] == 1:
            return _ask(form, "C2_AGAIN", NOT_FOUND)
        _forget_property(form)
        return [NOT_FOUND, *_general_buyer(form)]

    if len(found) > 1:
        form["property_choices"] = [p.property_id for p in found]
        return _ask_which(form)

    chosen = found[0]
    form["home_type"] = chosen.category
    if not chosen.is_available:  # C5 and C6: continue in lane A or B
        _forget_property(form)
        status = "under offer" if chosen.status == "under_offer" else "sold"
        return [f"{chosen.address} is {status}. {GONE}", *_general_buyer(form)]

    form["property_id"] = chosen.property_id  # C4
    form["qualified"] = True
    details = (
        f"{_to_visitor(form, 'Good news')}! {chosen.address} is available. It's a {chosen.property_type.lower()} "
        f"with {_bedrooms(chosen)}, priced at £{chosen.price:,}."
    )
    return [details, *_lane_e(form)]


def _ask_which(form: dict) -> list[str]:
    choices = [PROPERTY_BY_ID[i] for i in form["property_choices"]]
    if len(choices) > MAX_CHOICES_LISTED:
        text = f"I found {len(choices)} properties like that. The full name or address would help."
    else:
        text = "I found these properties:\n" + "\n".join(f"- {p.address}, {p.town}" for p in choices)
    return _ask(form, "C2_WHICH", text)


def _lane_d(form: dict) -> list[str]:
    """Seller."""
    if form["postcode"] is None:
        return _ask(form, "D1")
    check = check_seller_postcode(form["postcode"])  # D2
    if not check.qualified:
        return _close(form, CLOSINGS[check.closing])
    form["qualified"] = True
    return [f"{_to_visitor(form, 'Good news')}! We can help you sell your home at {form['postcode']}.", *_lane_e(form)]


def _lane_e(form: dict) -> list[str]:
    """Contact details and close. Only reached by qualified visitors."""
    if form["phone"] is None:
        return _ask(form, "E1")
    if form["email"] is None:
        return _ask(form, "E2")
    try:
        form["lead_id"] = leads.save_lead(_lead(form), form["lead_id"])
    except leads.LeadNotSaved:
        return _ask(form, "E3", NOT_SAVED)  # saving is tried again on the next message
    form["stage"] = "more_help"
    return _ask(form, "E3", f"{_to_visitor(form, 'Thank you')}. {CALL_BACK}")


def _lead(form: dict) -> dict:
    chosen = PROPERTY_BY_ID.get(form["property_id"])
    if form["intent"] == "sell":
        journey = "seller"
    else:
        journey = "specific_property" if chosen else form["home_type"]
    return {
        "name": form["name"],
        "journey": journey,
        "property": chosen.address if chosen else None,
        "budget": form["budget"],
        "postcode": chosen.postcode if chosen else form["postcode"],
        "phone": form["phone"],
        "email": form["email"],
    }


def _to_visitor(form: dict, phrase: str) -> str:
    """'Good news' -> 'Good news, Sam', if we know the name."""
    return f"{phrase}, {form['name']}" if form["name"] else phrase


def _bedrooms(p: Property) -> str:
    return f"{p.bedrooms} bedroom" + ("" if p.bedrooms == 1 else "s")
