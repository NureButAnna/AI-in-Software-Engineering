import json
from collections import deque
from typing import Protocol


class TextProvider(Protocol):
    def generate(self, prompt: str) -> str: ...


class MockLLM:
    def __init__(self, *responses):
        self.responses = deque(responses)
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        if not self.responses:
            raise AssertionError("Unexpected provider call")
        response = self.responses.popleft()
        if isinstance(response, Exception):
            raise response
        return response


DEMO_UNIVERSITY = {
    "category": "university",
    "priority": "low",
    "summary": "Університет отримав заяву; від вас нічого не потрібно.",
    "documents": ["заява"],
    "dates": [{"date": "2027-02-20", "kind": "other"}],
    "deadline": None,
}
DEMO_VISA = {
    "category": "visa",
    "priority": "medium",
    "summary": "Посольство просить лист про зарахування. Дедлайн: 15.05.2027.",
    "documents": ["лист про зарахування"],
    "dates": [{"date": "2027-05-15", "kind": "deadline"}],
    "deadline": "2027-05-15",
}


def demo_mock(scenario, algorithm):
    """Двійник для показу у Swagger: valid, invalid, timeout; для агента ще lookup."""
    if scenario == "timeout":
        return MockLLM(TimeoutError())
    if scenario == "invalid":
        return MockLLM("{")
    if algorithm != "agent":
        return MockLLM(json.dumps(DEMO_UNIVERSITY, ensure_ascii=False))
    if scenario == "lookup":
        return MockLLM(
            json.dumps({"action": "lookup_card", "card_id": "C-VISA"}),
            json.dumps({"action": "finish", "suggestion": DEMO_VISA}, ensure_ascii=False),
        )
    return MockLLM(json.dumps({"action": "finish", "suggestion": DEMO_UNIVERSITY}, ensure_ascii=False))
