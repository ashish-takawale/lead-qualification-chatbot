"""The LangGraph graph. Every message goes through the same steps:

hide contact details -> understand -> answer (if there is a side question) -> decide -> reply
"""

import logging
import re
import time
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from bot.flow import handle_message, new_form
from bot.llm import AIUnavailable, Understanding, answer_side_question, understand
from bot.messages import AI_DOWN, CANNOT_LOOK_UP, GREETING, OFF_TOPIC, QUESTIONS
from bot.parsers import hide_contact_details

logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH = 1000
HISTORY_LENGTH = 6  # enough for Gemini to understand short replies such as "no"


class State(TypedDict, total=False):
    # Kept for the whole conversation
    form: dict           # what we know about the visitor, and the current step
    history: list[str]   # recent messages, with contact details hidden

    # Replaced for every message
    message: str
    phone: str | None
    email: str | None
    understood: dict | None  # None if Gemini was unavailable
    side_answer: str | None
    messages: list[str]
    reply: str


def hide_details(state: State) -> State:
    """Python: take out the phone number and email before Gemini sees the message."""
    message, phone, email = hide_contact_details(state["message"][:MAX_MESSAGE_LENGTH])
    return {"message": message, "phone": phone, "email": email, "side_answer": None}


def understand_message(state: State) -> State:
    """Gemini: turn the message into details and side questions."""
    other_words = re.sub(r"\[PHONE\]|\[EMAIL\]|\W", "", state["message"])
    if not other_words:
        return {"understood": Understanding().model_dump()}  # nothing for Gemini to read
    try:
        return {"understood": understand(state["message"], state["history"]).model_dump()}
    except AIUnavailable:
        return {"understood": None}


def has_side_question(state: State) -> str:
    understood = state["understood"]
    return "answer" if understood and understood["side_question"] else "decide"


def answer(state: State) -> State:
    """Gemini: answer the side question using the FAQ and property tools."""
    try:
        return {"side_answer": answer_side_question(state["understood"]["side_question"])}
    except AIUnavailable:
        return {"side_answer": CANNOT_LOOK_UP}


def decide(state: State) -> State:
    """Python: update the form, apply the rules and choose what to say next."""
    form = state["form"]
    if state["understood"] is None:
        return {"messages": [AI_DOWN, QUESTIONS[form["step"]]]}  # stay on the same step
    said = Understanding(**state["understood"])
    form, messages = handle_message(form, said, state["phone"], state["email"])
    if said.off_topic and not state["side_answer"]:
        messages = [OFF_TOPIC, *messages]
    return {"form": form, "messages": messages}


def write_reply(state: State) -> State:
    """Python: put the side answer and the next question together."""
    parts = [state["side_answer"], *state["messages"]]
    reply = "\n\n".join(part for part in parts if part)
    history = [*state["history"], f"Visitor: {state['message']}", f"Bot: {reply}"]
    return {"reply": reply, "history": history[-HISTORY_LENGTH:]}


def build_graph():
    graph = StateGraph(State)
    graph.add_node("hide_details", hide_details)
    graph.add_node("understand", understand_message)
    graph.add_node("answer", answer)
    graph.add_node("decide", decide)
    graph.add_node("write_reply", write_reply)

    graph.add_edge(START, "hide_details")
    graph.add_edge("hide_details", "understand")
    graph.add_conditional_edges("understand", has_side_question, ["answer", "decide"])
    graph.add_edge("answer", "decide")
    graph.add_edge("decide", "write_reply")
    graph.add_edge("write_reply", END)

    # Remembers each conversation until the app restarts.
    return graph.compile(checkpointer=InMemorySaver())


class Chatbot:
    """What the web page and the command line use."""

    def __init__(self):
        self.graph = build_graph()

    def start(self, conversation_id: str) -> str:
        """Begin a conversation and return the greeting."""
        greeting = f"{GREETING} {QUESTIONS['HOME']}"
        self.graph.update_state(
            self._settings(conversation_id),
            {"form": new_form(), "history": [f"Bot: {greeting}"]},
            as_node="write_reply",
        )
        return greeting

    def reply(self, conversation_id: str, message: str) -> str:
        started = time.perf_counter()
        result = self.graph.invoke({"message": message}, self._settings(conversation_id))
        logger.info(
            "chat=%s step=%s qualified=%s time=%.1fs",
            conversation_id[:8],
            result["form"]["step"],
            "yes" if result["form"]["qualified"] else "no",
            time.perf_counter() - started,
        )
        return result["reply"]

    def form(self, conversation_id: str) -> dict:
        """What the bot knows about the visitor. Used for evaluation."""
        return self.graph.get_state(self._settings(conversation_id)).values["form"]

    @staticmethod
    def _settings(conversation_id: str) -> dict:
        return {"configurable": {"thread_id": conversation_id}}
