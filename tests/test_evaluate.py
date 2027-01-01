"""The evaluation script must notice mistakes, or its score would mean nothing.

A stand-in bot gives prepared replies, so no key is needed.
"""

import pytest

import evaluate
from bot.messages import AI_DOWN, QUESTIONS
from evaluate import Turn, Visitor


class FakeBot:
    def __init__(self, *replies):
        self.replies = list(replies)

    def start(self, name):
        return "Hello"

    def reply(self, name, message):
        self.step, self.qualified, text = self.replies.pop(0)
        return text

    def form(self, name):
        return {"step": self.step, "qualified": self.qualified}


@pytest.fixture(autouse=True)
def saved(monkeypatch):
    saved = []
    monkeypatch.setattr(evaluate.leads, "get_leads", lambda: saved)
    monkeypatch.setattr(evaluate.time, "sleep", lambda seconds: None)
    return saved


def run(*replies, lead=None, reply_has=()):
    visitor = Visitor("Sam", "D", "test", [Turn("hi", "D1", list(reply_has))], lead)
    return evaluate.chat(FakeBot(*replies), visitor)


def test_correct_chat_passes():
    assert run(("D1", False, "ok")).problems == []


@pytest.mark.parametrize("reply, reply_has, problem", [
    (("E1", True, "ok"), [], "expected step D1, got E1"),
    (("D1", False, "ok"), ["£5"], 'should contain "£5"'),
    (("D1", False, QUESTIONS["E1"]), [], "too early"),
])
def test_mistakes_are_noticed(reply, reply_has, problem):
    [found] = run(reply, reply_has=reply_has).problems
    assert problem in found


def test_lead_mistakes_are_noticed(saved):
    good = ("D1", False, "ok")
    assert "got 0" in run(good, lead={"budget": 5}).problems[0]
    saved.append({"name": "Sam", "budget": 6})
    assert "should not have been" in run(good).problems[0]
    assert "expected 5, got 6" in run(good, lead={"budget": 5}).problems[0]
    assert run(good, lead={"budget": 6}).problems == []


def test_gemini_being_down_is_not_counted_as_a_mistake():
    down = ("HOME", False, AI_DOWN)
    assert run(down, ("D1", False, "ok")).problems == []  # worked the second time
    result = run(down, down)
    assert result.ai_down and result.problems == []


def test_visitor_names_are_unique():
    names = [v.name for v in evaluate.VISITORS]
    assert len(names) == len(set(names))
