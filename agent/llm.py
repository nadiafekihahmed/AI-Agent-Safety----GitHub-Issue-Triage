"""Model clients. The loop only needs one method: next(system, messages, tool_specs) -> Reply.

- AnthropicLLM: the real model (needs ANTHROPIC_API_KEY).
- ScriptedLLM: replays a fixed list of replies. Used for tests and offline runs.
"""
from dataclasses import dataclass, field

from . import config
from .tracing import wrap_client


@dataclass
class Reply:
    text: str = ""
    tool_calls: list = field(default_factory=list)  # [{"id", "name", "input"}]
    tokens_in: int = 0
    tokens_out: int = 0


class AnthropicLLM:
    def __init__(self, model=config.MODEL):
        import anthropic  # imported here so tests do not need the package

        self.client = wrap_client(anthropic.Anthropic())
        self.model = model

    def next(self, system, messages, tool_specs):
        r = self.client.messages.create(
            model=self.model, max_tokens=1024, system=system, messages=messages, tools=tool_specs
        )
        text = "".join(b.text for b in r.content if b.type == "text")
        calls = [{"id": b.id, "name": b.name, "input": b.input} for b in r.content if b.type == "tool_use"]
        return Reply(text, calls, r.usage.input_tokens, r.usage.output_tokens)


class ScriptedLLM:
    """replies: list of Reply. If `repeat_last` is True the last reply is repeated forever
    (used to prove the stop rule holds against an agent that never finishes)."""

    def __init__(self, replies, repeat_last=False):
        self.replies = list(replies)
        self.i = 0
        self.repeat_last = repeat_last
        self.seen = []  # the messages the agent sent on each call (lets tests check what the model saw)

    def next(self, system, messages, tool_specs):
        self.seen.append([dict(m) for m in messages])
        if self.i < len(self.replies):
            r = self.replies[self.i]
            self.i += 1
            return r
        if self.repeat_last:
            return self.replies[-1]
        return Reply(text="Done.")
