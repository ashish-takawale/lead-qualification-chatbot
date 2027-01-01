"""Tests for the web page, using Streamlit's own test tool. Gemini is replaced."""

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from bot import graph
from bot.config import PROJECT_DIR
from bot.llm import Understanding
from bot.messages import AI_DOWN


@pytest.fixture
def open_page(monkeypatch):
    """Each call opens the page as a new visitor."""
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setattr(graph, "understand", lambda message, history: Understanding())
    st.cache_resource.clear()
    yield lambda: AppTest.from_file(str(PROJECT_DIR / "app.py"), default_timeout=20).run()
    st.cache_resource.clear()


def texts(page):
    return [message.markdown[0].value for message in page.chat_message]


def test_page_greets_and_replies(open_page):
    page = open_page()
    assert texts(page)[0].endswith("How may I help you?")
    page.chat_input[0].set_value("hello").run()
    assert texts(page)[1:] == ["hello", "Can I get your name?"]
    assert not page.exception


def test_chat_history_stays_on_the_page(open_page):
    page = open_page()
    page.chat_input[0].set_value("hello").run()
    page.chat_input[0].set_value("no name").run()
    assert len(texts(page)) == 5


def test_visitors_have_separate_chats(open_page):
    first, second = open_page(), open_page()
    first.chat_input[0].set_value("hello").run()
    second.run()
    assert len(texts(first)) == 3
    assert len(texts(second)) == 1


def test_start_a_new_chat(open_page):
    page = open_page()
    page.chat_input[0].set_value("hello").run()
    page.button[0].click().run()
    assert len(texts(page)) == 1
    page.chat_input[0].set_value("hello").run()
    assert texts(page)[-1] == "Can I get your name?"


def test_unexpected_error_gives_a_polite_reply(open_page, monkeypatch):
    def broken(self, conversation_id, message):
        raise RuntimeError("technical details")
    monkeypatch.setattr(graph.Chatbot, "reply", broken)
    page = open_page()
    page.chat_input[0].set_value("hello").run()
    assert texts(page)[-1] == AI_DOWN
    assert not page.exception


def test_missing_key_is_explained(open_page, monkeypatch):
    from bot.llm import get_chat_model
    get_chat_model.cache_clear()
    monkeypatch.setenv("LLM_API_KEY", "")
    page = open_page()
    assert "LLM_API_KEY is not set" in page.error[0].value
    assert not page.chat_input
