"""Full conversations, written from flowchart.png before the code.

Gemini is replaced: each test says what Gemini would have understood, for example
chat.say("1.5 mil", budget="1.5m"). Everything else is the real code and data.
"""

import pytest

from bot import graph, leads
from bot.llm import AIUnavailable, Understanding

# Wording copied from the flowchart and the brief.
HOME = "How may I help you?"
NAME = "Can I get your name?"
SPECIFIC = "Do you have a specific property in mind?"
HOME_TYPE = "Are you looking for a new-build or a resale home?"
BUDGET = "What is your budget?"
AREA = "Postcode of your location of interest?"
WHICH = "Which property is it?"
SELLER_POSTCODE = "What is your postcode?"
PHONE = "Can I get your phone number?"
EMAIL = "Can I get your email address?"
CALL_BACK = "Someone will get in touch within 24 hours via phone or email."
ANYTHING_ELSE = "Is there anything else I can help you with?"
REASSIST = "How can I help you?"
GOODBYE = "Thank you for chatting with us. Goodbye."
OFFICE = "020 7946 0100"
M1 = "Sorry, we don't cater to new-build properties under £1 million."
M2 = "Sorry, we don't cater to the postcode you provided."
M3 = "Sorry, we have no available homes matching your requirements right now."
GONE = "Sorry, that one's gone. I can help you find a similar home."


class Chat:
    def __init__(self, monkeypatch):
        self.bot = graph.Chatbot()
        self.greeting = self.bot.start("test")
        self.understood = Understanding()
        self.seen_by_gemini = []
        self.questions = []
        monkeypatch.setattr(graph, "understand", self._understand)
        monkeypatch.setattr(graph, "answer_side_question", self._answer)

    def _understand(self, message, history):
        self.seen_by_gemini.append(message)
        if isinstance(self.understood, Exception):
            raise self.understood
        return self.understood

    def _answer(self, question):
        self.questions.append(question)
        return "SIDE ANSWER."

    def say(self, text, **understood):
        self.understood = Understanding(**understood)
        return self.bot.reply("test", text)

    def say_while_ai_is_down(self, text):
        self.understood = AIUnavailable()
        return self.bot.reply("test", text)

    # Shortcuts to reach the start of each lane
    def begin(self, **first):
        self.say("hi", **first)
        return self.say("sam", name="sam")

    def buyer(self, home_type):
        self.begin(intent="buy")
        self.say("no", has_specific_property=False)
        return self.say(home_type, home_type=home_type)

    def qualified_seller(self):
        self.begin(intent="sell")
        return self.say("GU1 3YD", postcode="GU1 3YD")


@pytest.fixture
def chat(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'leads.db').as_posix()}")
    leads.get_engine.cache_clear()
    yield Chat(monkeypatch)
    leads.get_engine().dispose()
    leads.get_engine.cache_clear()


def ends_with(reply, question):
    return reply.endswith(question)


def asks_for_contact(reply):
    return PHONE in reply or EMAIL in reply


def is_closing(reply, message):
    """A closing message, the office number and a goodbye, with no contact details asked."""
    return message in reply and OFFICE in reply and "Goodbye" in reply and not asks_for_contact(reply)


# ---------- Start ----------

def test_start_asks_each_question_in_order(chat):
    assert ends_with(chat.greeting, HOME)
    assert ends_with(chat.say("hello"), NAME)
    reply = chat.say("sam", name="sam")
    assert "Sam" in reply and "buy or sell" in reply
    assert ends_with(chat.say("buy", intent="buy"), SPECIFIC)
    assert ends_with(chat.say("no", has_specific_property=False), HOME_TYPE)


def test_name_is_asked_only_once(chat):
    chat.say("hello")
    reply = chat.say("I'd rather not say")
    assert NAME not in reply and "buy or sell" in reply


def test_name_is_used_from_then_on(chat):
    assert "Sam" in chat.qualified_seller()
    chat.say("07700 900123")
    assert "Sam" in chat.say("sam@example.com")
    chat.say("yes", wants_more_help=True)
    assert "Sam" in chat.say("Rosemount House", property_name="Rosemount House")


def test_no_name_still_reads_well(chat):
    chat.say("hello", intent="sell")
    chat.say("I'd rather not say")
    reply = chat.say("GU1 3YD", postcode="GU1 3YD")
    assert reply.startswith("Good news!") and "None" not in reply


def test_details_given_early_are_not_asked_again(chat):
    reply = chat.say("I'm Sam, I want a new-build for 1.5m",
                     name="Sam", intent="buy", home_type="new_build", budget="1.5m")
    assert ends_with(reply, SPECIFIC)
    assert ends_with(chat.say("no", has_specific_property=False), AREA)


def test_checks_still_run_on_details_given_early(chat):
    chat.say("I'm Sam, new-build, 800k",
             name="Sam", intent="buy", home_type="new_build", budget="800k")
    assert is_closing(chat.say("no", has_specific_property=False), M1)


# ---------- Lane A ----------

def test_lane_a_qualified(chat):
    assert ends_with(chat.buyer("new_build"), BUDGET)
    assert ends_with(chat.say("1.5m", budget="1.5m"), AREA)
    reply = chat.say("sw3 3rb", postcode="sw3 3rb")
    assert "Apartment 2, Aldermoor Place" in reply and "£1,230,000" in reply
    assert "2 bedrooms" in reply
    assert "Apartment 3" not in reply  # over budget
    assert ends_with(reply, PHONE)
    assert ends_with(chat.say("07700 900123"), EMAIL)
    reply = chat.say("sam@example.com")
    assert CALL_BACK in reply and ends_with(reply, ANYTHING_ELSE)
    assert ends_with(chat.say("no", wants_more_help=False), GOODBYE)

    [lead] = leads.get_leads()
    assert lead["name"] == "Sam"
    assert lead["journey"] == "new_build"
    assert lead["budget"] == 1_500_000
    assert lead["postcode"] == "SW3 3RB"
    assert lead["phone"] == "07700900123"
    assert lead["email"] == "sam@example.com"


def test_lane_a_m1(chat):
    chat.buyer("new_build")
    assert is_closing(chat.say("999,999", budget="999999"), M1)
    assert leads.get_leads() == []


def test_lane_a_m2(chat):
    chat.buyer("new_build")
    chat.say("1.5m", budget="1.5m")
    assert is_closing(chat.say("gu1 8xw", postcode="gu1 8xw"), M2)


@pytest.mark.parametrize("postcode, budget", [("GU5 5EG", "5m"), ("SW3 3RB", "1m")])
def test_lane_a_m3(chat, postcode, budget):
    chat.buyer("new_build")
    chat.say(budget, budget=budget)
    assert is_closing(chat.say(postcode, postcode=postcode), M3)


# ---------- Lane B ----------

def test_lane_b_qualified_with_a_small_budget(chat):
    assert ends_with(chat.buyer("resale"), BUDGET)
    assert ends_with(chat.say("50k", budget="50k"), AREA)  # no minimum
    reply = chat.say("sw3 5wu", postcode="sw3 5wu")
    assert "Rosemount House" in reply  # £3.3m: budget is not a filter
    assert ends_with(reply, PHONE)


@pytest.mark.parametrize("postcode, closing", [("GU5 7AQ", M2), ("GU1 9QZ", M3)])
def test_lane_b_not_qualified(chat, postcode, closing):
    chat.buyer("resale")
    chat.say("500k", budget="500k")
    assert is_closing(chat.say(postcode, postcode=postcode), closing)


# ---------- Lane C ----------

def specific(chat):
    chat.begin(intent="buy")
    return chat.say("yes", has_specific_property=True)


def test_lane_c_available(chat):
    assert ends_with(specific(chat), WHICH)
    reply = chat.say("Rosemount House", property_name="Rosemount House")
    assert "detached house" in reply.lower()
    assert "3 bedrooms" in reply and "£3,345,000" in reply
    assert ends_with(reply, PHONE)
    chat.say("07700 900123")
    chat.say("sam@example.com")
    [lead] = leads.get_leads()
    assert lead["journey"] == "specific_property"
    assert "Rosemount House" in lead["property"]


def test_lane_c_property_named_in_first_message(chat):
    assert ends_with(chat.say("I want Rosemount House", property_name="Rosemount House"), NAME)
    reply = chat.say("sam", name="sam")
    assert "£3,345,000" in reply and ends_with(reply, PHONE)


def test_lane_c_question_about_a_property_in_first_message(chat):
    chat.say("Is Rosemount House available?", side_question="Is Rosemount House available?",
             property_asked_about="Rosemount House")
    assert ends_with(chat.say("sam", name="sam"), PHONE)


def test_later_question_about_a_property_does_not_change_lane(chat):
    chat.buyer("new_build")
    reply = chat.say("Is Rosemount House available?",
                     side_question="Is Rosemount House available?",
                     property_asked_about="Rosemount House")
    assert ends_with(reply, BUDGET)


def test_lane_c_several_matches(chat):
    specific(chat)
    reply = chat.say("the old rectory", property_name="the old rectory")
    assert "Markham Square" in reply and "Sheen Road" in reply
    assert not asks_for_contact(reply)
    reply = chat.say("sheen road one", property_name="sheen road")
    assert "Sheen Road" in reply and ends_with(reply, PHONE)


def test_lane_c_choice_is_made_within_the_list(chat):
    specific(chat)
    chat.say("aldermoor place", property_name="aldermoor place")
    # "Apartment 2" alone matches many homes, but only one in the list.
    reply = chat.say("apartment 2", property_name="apartment 2")
    assert "£1,230,000" in reply and ends_with(reply, PHONE)


def test_lane_c_not_found_asks_once_more_then_continues_as_a_general_buyer(chat):
    specific(chat)
    reply = chat.say("Hogwarts", property_name="Hogwarts")
    assert "name or address" in reply and HOME_TYPE not in reply
    assert ends_with(chat.say("Hogwarts!", property_name="Hogwarts"), HOME_TYPE)
    assert ends_with(chat.say("resale", home_type="resale"), BUDGET)


def test_lane_c_gone_new_build(chat):
    specific(chat)
    reply = chat.say("apt 5", property_name="Apartment 5, Aldermoor Place")
    assert GONE in reply and ends_with(reply, BUDGET)
    assert ends_with(chat.say("1.5m", budget="1.5m"), AREA)
    assert ends_with(chat.say("sw3 3rb", postcode="sw3 3rb"), PHONE)


def test_lane_c_gone_new_build_under_one_million_is_m1(chat):
    specific(chat)
    chat.say("apt 5", property_name="Apartment 5, Aldermoor Place")
    assert is_closing(chat.say("900k", budget="900k"), M1)


def test_lane_c_gone_resale(chat):
    gone = next(p for p in graph_properties() if p.category == "resale" and not p.is_available)
    specific(chat)
    reply = chat.say(gone.address, property_name=gone.address)
    assert GONE in reply and ends_with(reply, BUDGET)
    assert ends_with(chat.say("300k", budget="300k"), AREA)


def test_lane_c_gone_does_not_ask_a_known_budget_again(chat):
    chat.begin(intent="buy", budget="1.5m")
    chat.say("yes", has_specific_property=True)
    reply = chat.say("apt 5", property_name="Apartment 5, Aldermoor Place")
    assert GONE in reply and BUDGET not in reply and ends_with(reply, AREA)


def graph_properties():
    from bot.rules import PROPERTIES
    return PROPERTIES


# ---------- Lane D ----------

def test_lane_d_qualified(chat):
    assert ends_with(chat.begin(intent="sell"), SELLER_POSTCODE)
    assert ends_with(chat.say("gu1 3yd", postcode="gu1 3yd"), PHONE)
    chat.say("07700 900123")
    chat.say("sam@example.com")
    assert leads.get_leads()[0]["journey"] == "seller"


def test_lane_d_m2(chat):
    chat.begin(intent="sell")
    assert is_closing(chat.say("KT10 3TQ", postcode="KT10 3TQ"), M2)


# ---------- Lane E ----------

def finish_seller(chat):
    chat.qualified_seller()
    chat.say("07700 900123")
    return chat.say("sam@example.com")


def test_lane_e_more_help_keeps_contact_details(chat):
    finish_seller(chat)
    assert ends_with(chat.say("yes", wants_more_help=True), REASSIST)
    assert ends_with(chat.say("buy", intent="buy"), SPECIFIC)
    reply = chat.say("Rosemount House", property_name="Rosemount House")
    assert CALL_BACK in reply and not asks_for_contact(reply)
    assert [lead["journey"] for lead in leads.get_leads()] == ["seller", "specific_property"]


def test_lane_e_new_request_instead_of_yes(chat):
    finish_seller(chat)
    assert ends_with(chat.say("I also want to buy", intent="buy"), SPECIFIC)


def test_lane_e_corrected_phone_updates_the_same_lead(chat):
    finish_seller(chat)
    chat.say("sorry, it's 07700 900456")
    [lead] = leads.get_leads()
    assert lead["phone"] == "07700900456"


def test_lead_that_cannot_be_saved_is_not_promised_a_call(chat, monkeypatch):
    def broken(*args, **kwargs):
        raise leads.LeadNotSaved
    real = leads.save_lead
    monkeypatch.setattr(leads, "save_lead", broken)
    reply = finish_seller(chat)
    assert CALL_BACK not in reply and OFFICE in reply
    monkeypatch.setattr(leads, "save_lead", real)
    assert CALL_BACK in chat.say("ok")  # tried again on the next message
    assert len(leads.get_leads()) == 1


# ---------- Contact details only from qualified leads ----------

def test_contact_details_given_too_early_are_not_kept(chat):
    chat.say("I'm Sam, 07700 900123, sam@example.com", name="Sam")
    chat.say("sell", intent="sell")
    assert ends_with(chat.say("GU1 3YD", postcode="GU1 3YD"), PHONE)
    assert leads.get_leads() == []


def test_gemini_never_sees_contact_details(chat):
    chat.qualified_seller()
    chat.say("07700 900123, do you charge?", side_question="Do you charge?")
    chat.say("sam@example.com thanks")
    seen = " ".join(chat.seen_by_gemini)
    assert "900123" not in seen and "example.com" not in seen


# ---------- At any step ----------

def test_side_question_then_same_step(chat):
    chat.buyer("new_build")
    reply = chat.say("are you open Sunday?", side_question="Are you open on Sunday?")
    assert reply.startswith("SIDE ANSWER.") and ends_with(reply, BUDGET)
    assert chat.questions == ["Are you open on Sunday?"]
    assert ends_with(chat.say("1.5m", budget="1.5m"), AREA)


def test_side_question_and_answer_together_moves_on(chat):
    chat.buyer("new_build")
    reply = chat.say("1.5m, open Sunday?", budget="1.5m", side_question="Open on Sunday?")
    assert reply.startswith("SIDE ANSWER.") and ends_with(reply, AREA)


@pytest.mark.parametrize("step", ["name", "which", "phone", "more_help"])
def test_side_question_returns_to_every_kind_of_step(chat, step):
    question = {"name": NAME, "which": WHICH, "phone": PHONE, "more_help": ANYTHING_ELSE}[step]
    {"name": lambda: chat.say("hi"), "which": lambda: specific(chat),
     "phone": chat.qualified_seller, "more_help": lambda: finish_seller(chat)}[step]()
    assert ends_with(chat.say("fees?", side_question="What are your fees?"), question)


def test_off_topic_is_declined_then_same_step(chat):
    chat.buyer("new_build")
    reply = chat.say("write a poem", off_topic=True)
    assert "only help" in reply and ends_with(reply, BUDGET)


@pytest.mark.parametrize("setup, text, understood, question", [
    ("budget", "loads", {}, BUDGET),
    ("budget", "500", {"budget": "500"}, BUDGET),
    ("area", "GU5", {"postcode": "GU5"}, AREA),
    ("phone", "12345", {}, PHONE),
    ("phone", "07700 90012", {}, PHONE),
    ("email", "sam@example", {}, EMAIL),
])
def test_invalid_input_is_asked_again_politely(chat, setup, text, understood, question):
    if setup in ("budget", "area"):
        chat.buyer("new_build")
        if setup == "area":
            chat.say("1.5m", budget="1.5m")
    else:
        chat.qualified_seller()
        if setup == "email":
            chat.say("07700 900123")
    reply = chat.say(text, **understood)
    assert reply.startswith("Sorry") and ends_with(reply, question)


# ---------- Changes of mind ----------

def test_switch_from_buying_to_selling(chat):
    chat.buyer("new_build")
    chat.say("1.5m", budget="1.5m")
    assert ends_with(chat.say("actually I want to sell", intent="sell"), SELLER_POSTCODE)


def test_switching_after_qualifying_needs_qualifying_again(chat):
    chat.qualified_seller()
    assert ends_with(chat.say("actually I want to buy", intent="buy"), SPECIFIC)


def test_switch_to_resale_keeps_the_budget(chat):
    chat.buyer("new_build")
    chat.say("1.5m", budget="1.5m")
    assert ends_with(chat.say("resale instead", home_type="resale"), AREA)


def test_lowering_the_budget_after_qualifying_is_checked_again(chat):
    chat.buyer("new_build")
    chat.say("1.5m", budget="1.5m")
    assert ends_with(chat.say("SW3 3RB", postcode="SW3 3RB"), PHONE)
    assert is_closing(chat.say("sorry, 900k", budget="900k"), M1)


def test_new_journey_after_a_closing_message(chat):
    chat.buyer("new_build")
    chat.say("800k", budget="800k")
    reply = chat.say("what about selling?", intent="sell")
    assert NAME not in reply and ends_with(reply, SELLER_POSTCODE)


def test_new_postcode_after_m2_continues_the_same_journey(chat):
    chat.buyer("new_build")
    chat.say("1.5m", budget="1.5m")
    chat.say("GU1 8XW", postcode="GU1 8XW")
    assert ends_with(chat.say("what about SW3 3RB?", postcode="SW3 3RB"), PHONE)


def test_unclear_message_after_goodbye_asks_buy_or_sell(chat):
    chat.buyer("new_build")
    chat.say("800k", budget="800k")
    assert "buy or sell" in chat.say("hmm")


def test_bye_after_goodbye_does_not_restart(chat):
    finish_seller(chat)
    chat.say("no", wants_more_help=False)
    assert ends_with(chat.say("bye", wants_more_help=False), GOODBYE)


# ---------- Problems ----------

def test_ai_failure_apologises_and_keeps_the_place(chat):
    chat.buyer("new_build")
    reply = chat.say_while_ai_is_down("1.5m")
    assert reply.startswith("Sorry") and ends_with(reply, BUDGET)
    assert ends_with(chat.say("1.5m", budget="1.5m"), AREA)


def test_side_question_failure_still_moves_on(chat, monkeypatch):
    def broken(question):
        raise AIUnavailable
    monkeypatch.setattr(graph, "answer_side_question", broken)
    chat.buyer("new_build")
    reply = chat.say("1.5m, fees?", budget="1.5m", side_question="Fees?")
    assert OFFICE in reply and ends_with(reply, AREA)


def test_contact_details_alone_work_without_ai(chat):
    chat.qualified_seller()
    assert ends_with(chat.say_while_ai_is_down("07700 900123"), EMAIL)


def test_conversations_are_kept_apart(chat):
    chat.buyer("new_build")
    chat.bot.start("other")
    chat.understood = Understanding()
    assert ends_with(chat.bot.reply("other", "hi"), NAME)
    assert ends_with(chat.say("1.5m", budget="1.5m"), AREA)


def test_each_reply_is_logged_without_personal_details(chat, caplog):
    caplog.set_level("INFO", logger="bot")
    chat.qualified_seller()
    chat.say("07700 900123")
    chat.say("sam@example.com")
    assert "step=E1 qualified=yes" in caplog.text
    assert "step=E3 qualified=yes" in caplog.text
    for private in ("Sam", "07700", "900123", "sam@example.com", "GU1"):
        assert private not in caplog.text
