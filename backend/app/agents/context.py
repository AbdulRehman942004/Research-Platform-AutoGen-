"""Context-window management for the LLM agents.

The GroupChat hands every agent the full message history on each turn. On a low
tokens-per-minute plan that can exceed the provider limit in a single request,
so we cap history (recent messages + a total/per-message token budget).

Dropping messages, however, can orphan tool-call/tool-response pairs, which
OpenAI rejects ("messages with role 'tool' must be a response to a preceding
message with 'tool_calls'"). The :class:`ToolPairRepair` transform runs last to
remove any orphaned tool messages and dangling tool-call messages so the
truncated history is always valid.
"""

from __future__ import annotations

from autogen.agentchat.contrib.capabilities import transform_messages, transforms

from app.config import get_settings


def _has_tool_calls(msg: dict) -> bool:
    return bool(msg.get("tool_calls") or msg.get("function_call"))


def _is_tool_msg(msg: dict) -> bool:
    return msg.get("role") in ("tool", "function") or "tool_responses" in msg


class ToolPairRepair:
    """Removes orphaned tool messages and dangling tool-call messages.

    Applied after the history/token limiters so the remaining window keeps every
    ``tool`` message adjacent to the assistant ``tool_calls`` it answers.
    """

    def apply_transform(self, messages: list[dict]) -> list[dict]:
        n = len(messages)
        drop = [False] * n

        # 1) Drop tool messages whose parent assistant (the nearest preceding
        #    non-tool message) does not contain tool_calls.
        for idx, msg in enumerate(messages):
            if _is_tool_msg(msg):
                j = idx - 1
                while j >= 0 and _is_tool_msg(messages[j]):
                    j -= 1
                parent = messages[j] if j >= 0 else None
                if not (parent and _has_tool_calls(parent)):
                    drop[idx] = True

        # 2) Drop assistant tool-call messages not followed by a tool response
        #    (their responses may have been dropped above or by the limiters).
        for idx, msg in enumerate(messages):
            if msg.get("role") == "assistant" and _has_tool_calls(msg):
                k = idx + 1
                while k < n and drop[k]:
                    k += 1
                nxt = messages[k] if k < n else None
                if not (nxt and _is_tool_msg(nxt)):
                    drop[idx] = True

        return [m for i, m in enumerate(messages) if not drop[i]]

    def get_logs(self, pre: list[dict], post: list[dict]) -> tuple[str, bool]:
        removed = len(pre) - len(post)
        if removed > 0:
            return f"Repaired tool pairing: removed {removed} orphaned message(s).", True
        return "", False


def build_context_transforms() -> transform_messages.TransformMessages:
    """Build the ordered context-limiting transform chain for an agent."""
    settings = get_settings()
    return transform_messages.TransformMessages(
        transforms=[
            transforms.MessageHistoryLimiter(
                max_messages=settings.context_max_messages, keep_first_message=True
            ),
            transforms.MessageTokenLimiter(
                max_tokens=settings.context_max_tokens,
                max_tokens_per_message=settings.context_max_tokens_per_message,
                model="gpt-4o",
            ),
            ToolPairRepair(),
        ]
    )
