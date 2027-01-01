"""All the fixed wording. Gemini never writes or changes these.

The questions and closing messages come from flowchart.png and the brief.
"""

OFFICE_NUMBER = "020 7946 0100"

GREETING = "Hello, and welcome to Ashcombe & Rowe Estates."

# The question for each step. A1, B2 and so on are the step names in the flowchart.
QUESTIONS = {
    "HOME": "How may I help you?",
    "NAME": "Can I get your name?",
    "BUY_OR_SELL": "Are you looking to buy or sell a home?",
    "SPECIFIC": "Do you have a specific property in mind?",
    "HOME_TYPE": "Are you looking for a new-build or a resale home?",
    "A1": "What is your budget?",
    "A3": "Postcode of your location of interest?",
    "B1": "What is your budget?",
    "B2": "Postcode of your location of interest?",
    "C1": "Which property is it?",
    "C2_AGAIN": "Could you give me its name or address once more?",
    "C2_WHICH": "Which one do you mean?",
    "D1": "What is your postcode?",
    "E1": "Can I get your phone number?",
    "E2": "Can I get your email address?",
    "E3": "Is there anything else I can help you with?",
    "REASSIST": "How can I help you?",
    "END": "",
}

# Said before asking again, when the visitor's reply could not be used.
_NOT_CLEAR = "Sorry, I didn't quite catch that."
_BAD_BUDGET = "Sorry, I need an amount in pounds, such as £750,000 or £1.5m."
_BAD_POSTCODE = "Sorry, I need a full UK postcode, such as GU5 7AQ."
_OR_CALL = f"If you'd rather not share it, you can call us on {OFFICE_NUMBER}."
ASK_AGAIN = {
    "BUY_OR_SELL": _NOT_CLEAR,
    "SPECIFIC": _NOT_CLEAR,
    "HOME_TYPE": _NOT_CLEAR,
    "A1": _BAD_BUDGET,
    "B1": _BAD_BUDGET,
    "A3": _BAD_POSTCODE,
    "B2": _BAD_POSTCODE,
    "D1": _BAD_POSTCODE,
    "E1": f"Sorry, I need a full phone number, such as 07700 900123. {_OR_CALL}",
    "E2": f"Sorry, I need a full email address, such as name@example.com. {_OR_CALL}",
    "E3": _NOT_CLEAR,
}

_CALL_AND_GOODBYE = f"You can call our office on {OFFICE_NUMBER}. Goodbye."
CLOSINGS = {
    "M1": f"Sorry, we don't cater to new-build properties under £1 million. {_CALL_AND_GOODBYE}",
    "M2": f"Sorry, we don't cater to the postcode you provided. {_CALL_AND_GOODBYE}",
    "M3": "Sorry, we have no available homes matching your requirements right now. "
          f"{_CALL_AND_GOODBYE}",
}

CALL_BACK = "Someone will get in touch within 24 hours via phone or email."
GOODBYE = "Thank you for chatting with us. Goodbye."

NOT_FOUND = "Sorry, I couldn't find that property."
GONE = "Sorry, that one's gone. I can help you find a similar home."

OFF_TOPIC = "Sorry, I can only help with buying or selling a home and questions about our agency."
NO_ANSWER = (
    "Sorry, I don't have that information. "
    f"Please call our office on {OFFICE_NUMBER} and the team will be happy to help."
)
CANNOT_LOOK_UP = (
    "Sorry, I can't look that up at the moment. "
    f"Please try again shortly, or call our office on {OFFICE_NUMBER}."
)
AI_DOWN = (
    "Sorry, I'm having trouble replying at the moment. "
    f"Please try again shortly, or call our office on {OFFICE_NUMBER}."
)
NOT_SAVED = (
    "Sorry, I couldn't pass your details to the team just now. "
    f"Please call our office on {OFFICE_NUMBER}."
)
