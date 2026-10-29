from app.chat.llm import LLMResponse, Message, ToolSpec


class ScriptedProvider:
    """Returns queued LLMResponse objects in order and records every call."""

    name = "fake"
    model = "scripted"

    def __init__(self, responses: list[LLMResponse] | None = None):
        self.responses = list(responses or [])
        self.calls: list[tuple[str, list[Message], list[ToolSpec]]] = []

    def chat(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> LLMResponse:
        self.calls.append((system, list(messages), list(tools)))
        if not self.responses:
            raise AssertionError("ScriptedProvider has no more queued responses")
        return self.responses.pop(0)
