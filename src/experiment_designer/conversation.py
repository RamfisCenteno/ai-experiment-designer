from typing import Literal

Role = Literal["user", "assistant"]


class ConversationHistory:

    def __init__(self):
        self._messages: list[dict[str, str]] = []

    def add_message(self, role: Role, content: str) -> None:
        if role not in ("user", "assistant"):
            raise ValueError(f"Invalid role: {role}")

        self._messages.append({
            "role": role,
            "content": content,
        })

    def get_messages(self) -> list[dict[str, str]]:
        return [message.copy() for message in self._messages]

    def clear(self) -> None:
        self._messages.clear()