"""The chat web page.

Run: streamlit run app.py
"""

import logging
import uuid

import streamlit as st

from bot.config import ConfigError
from bot.graph import MAX_MESSAGE_LENGTH, Chatbot
from bot.llm import get_chat_model
from bot.log import set_up_logging
from bot.messages import AI_DOWN

logger = logging.getLogger(__name__)


@st.cache_resource
def get_bot() -> Chatbot:
    """One bot is shared by all visitors. Each conversation has its own id."""
    get_chat_model()  # fail now if the key is missing, not in the middle of a chat
    return Chatbot()


def start_conversation(bot: Chatbot) -> None:
    st.session_state.conversation_id = str(uuid.uuid4())
    greeting = bot.start(st.session_state.conversation_id)
    st.session_state.messages = [("assistant", greeting)]


def get_reply(bot: Chatbot, message: str) -> str:
    try:
        return bot.reply(st.session_state.conversation_id, message)
    except Exception as error:
        # Visitors should never see a technical error. Only the type is logged, for privacy.
        chat = st.session_state.conversation_id[:8]
        logger.error("chat=%s reply failed: %s", chat, type(error).__name__)
        return AI_DOWN


st.set_page_config(page_title="Ashcombe & Rowe Estates", page_icon="🏡")
set_up_logging()

try:
    bot = get_bot()
except ConfigError as error:
    st.error(str(error))
    st.stop()

# Streamlit runs this file again after every message. session_state is what it remembers.
if "messages" not in st.session_state:
    start_conversation(bot)

st.title("Ashcombe & Rowe Estates")
st.caption(
    "You're chatting with an AI assistant. "
    "We only use your details to respond to your enquiry."
)

for role, text in st.session_state.messages:
    with st.chat_message(role):
        st.markdown(text)

message = st.chat_input("Type your message", max_chars=MAX_MESSAGE_LENGTH)
if message and message.strip():
    with st.chat_message("user"):
        st.markdown(message)
    with st.chat_message("assistant"):
        with st.spinner("Typing..."):
            reply = get_reply(bot, message)
        st.markdown(reply)
    st.session_state.messages += [("user", message), ("assistant", reply)]

if len(st.session_state.messages) > 1:
    st.button("Start a new chat", on_click=start_conversation, args=(bot,))
