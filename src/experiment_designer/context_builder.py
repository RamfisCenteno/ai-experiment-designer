from pathlib import Path
from .conversation import ConversationHistory

class ContextBuilder:

    def __init__(self, instructions_path: Path):
        self.instructions_path = instructions_path

    def load_instructions(self) -> str:

        if self.instructions_path is None:
            return None

        return self.instructions_path.read_text(
            encoding="utf-8"
        ).strip()

    def build(self, message: str, history: ConversationHistory | None = None) -> dict:
        return {
            "instructions": self.load_instructions(),
            "message": message,
            "history": history.get_messages() if history else [],
        }