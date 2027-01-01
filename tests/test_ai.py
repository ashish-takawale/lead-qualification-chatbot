"""Tests for the AI parts that need no key: Gemini is replaced by simple stand-ins.

To check the real Gemini, run: python check_ai.py
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor

import pytest
from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage

from bot import config, faq, llm


class WordEmbeddings(Embeddings):
    """A stand-in for Gemini: texts that share words get similar numbers."""

    def __init__(self):
        self.documents_embedded = 0

    def embed_query(self, text):
        numbers = [0.0] * 2000
        for word in re.findall(r"[a-z]+", text.lower()):
            numbers[sum(ord(c) * 31**i for i, c in enumerate(word)) % 2000] += 1
        return numbers

    def embed_documents(self, texts):
        self.documents_embedded += len(texts)
        return [self.embed_query(text) for text in texts]


class FakeGemini:
    """A stand-in for Gemini that gives prepared replies, in order."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.received = []

    def with_structured_output(self, schema):
        return self

    def bind_tools(self, tools, tool_choice):
        return self

    def invoke(self, messages):
        self.received.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def use_gemini(monkeypatch):
    def use(*replies):
        fake = FakeGemini(*replies)
        monkeypatch.setattr(llm, "get_chat_model", lambda: fake)
        return fake
    return use


def call_tool(name, **args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": "1"}])


# ---------- FAQ search ----------

def test_each_faq_row_is_one_chunk():
    faqs = faq.load_faqs()
    assert len(faqs) == 47
    assert faqs[0].id == "FAQ-001"
    assert faqs[0].page_content.startswith("title: Who are Ashcombe & Rowe Estates? | text: ")


def test_faq_index_is_saved_and_reused(tmp_path, monkeypatch):
    first = WordEmbeddings()
    store = faq.build_store(first, tmp_path)
    assert first.documents_embedded == 47

    second = WordEmbeddings()
    faq.build_store(second, tmp_path)
    assert second.documents_embedded == 0  # reused, so no extra Gemini calls

    monkeypatch.setattr(faq, "get_store", lambda: store)
    results = faq.search_faqs("What are your selling fees?")
    assert len(results) == faq.RESULTS
    assert "1.5%" in results[0]["answer"]


def test_visitors_arriving_together_share_one_index(tmp_path, monkeypatch):
    embeddings = WordEmbeddings()
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setattr(config, "CHROMA_DIR", tmp_path)
    monkeypatch.setattr(faq, "GoogleGenerativeAIEmbeddings", lambda **settings: embeddings)
    faq._open_store.cache_clear()
    try:
        with ThreadPoolExecutor(8) as pool:
            stores = list(pool.map(lambda _: faq.get_store(), range(8)))
    finally:
        faq._open_store.cache_clear()
    assert all(store is stores[0] for store in stores)
    assert embeddings.documents_embedded == 47


# ---------- Understanding ----------

def test_understand_sends_the_conversation(use_gemini):
    gemini = use_gemini(llm.Understanding(budget="1.5m"))
    assert llm.understand("about 1.5 mil", ["Bot: What is your budget?"]).budget == "1.5m"
    sent = gemini.received[0][1].content
    assert "What is your budget?" in sent and "about 1.5 mil" in sent


@pytest.mark.parametrize("failure", [TimeoutError("slow"), None])
def test_gemini_failure_becomes_ai_unavailable(use_gemini, failure):
    use_gemini(failure)
    with pytest.raises(llm.AIUnavailable):
        llm.understand("hello")


def test_visitor_message_is_not_logged_on_failure(use_gemini, caplog):
    use_gemini(ValueError("bad request: my secret message"))
    with pytest.raises(llm.AIUnavailable):
        llm.understand("my secret message")
    assert "secret" not in caplog.text


# ---------- Side questions ----------

def test_answer_uses_the_property_data(use_gemini):
    gemini = use_gemini(
        call_tool("look_up_property", name_or_address="Rosemount House"),
        AIMessage("It has 3 bedrooms."),
    )
    assert llm.answer_side_question("How many bedrooms?") == "It has 3 bedrooms."
    assert '"bedrooms": 3' in gemini.received[1][1].content


def test_no_answer_in_the_data_gives_the_office_number(use_gemini):
    use_gemini(
        call_tool("look_up_property", name_or_address="Buckingham Palace"),
        AIMessage("NO_ANSWER"),
    )
    answer = llm.answer_side_question("How much is Buckingham Palace?")
    assert answer == llm.NO_ANSWER
    assert "020 7946 0100" in answer


def test_phone_number_must_come_from_the_data(use_gemini, monkeypatch):
    chelsea = [{"question": "Chelsea phone?", "answer": "Phone: 020 7946 0210."}]
    monkeypatch.setattr(llm, "search_faqs", lambda question: chelsea)
    for number, allowed in [("020 7946 0210", True), ("020 7946 0100", False)]:
        answer = f"Call Chelsea on {number}."
        use_gemini(call_tool("search_company_faqs", question="phone"), AIMessage(answer))
        expected = answer if allowed else llm.NO_ANSWER
        assert llm.answer_side_question("Chelsea phone?") == expected


def test_failed_faq_search_becomes_ai_unavailable(use_gemini, monkeypatch):
    def broken(question):
        raise ConnectionError
    monkeypatch.setattr(llm, "search_faqs", broken)
    use_gemini(call_tool("search_company_faqs", question="fees"))
    with pytest.raises(llm.AIUnavailable):
        llm.answer_side_question("What are your fees?")


def test_unclear_property_lists_only_available_homes():
    # Apartment 5 is under offer.
    result = json.loads(llm.look_up_property.invoke({"name_or_address": "Aldermoor Place"}))
    assert len(result["available_examples"]) == 4
    assert not any("Apartment 5" in address for address in result["available_examples"])


# ---------- Settings ----------

def test_missing_key_gives_a_clear_message(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "your-gemini-api-key")
    with pytest.raises(config.ConfigError, match="LLM_API_KEY is not set"):
        config.get_llm_key()


def test_one_key_is_enough(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "main-key")
    monkeypatch.setenv("EMBEDDING_API_KEY", "your-gemini-api-key")
    assert config.get_embedding_key() == "main-key"
    monkeypatch.setenv("EMBEDDING_API_KEY", "other-key")
    assert config.get_embedding_key() == "other-key"


def test_other_providers_are_refused(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(config.ConfigError, match="only 'gemini'"):
        config.check_provider("LLM_PROVIDER")
