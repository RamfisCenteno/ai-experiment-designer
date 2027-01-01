from pydantic import BaseModel, Field


class ToolCall(BaseModel):
    call_id: str
    name: str
    namespace: str | None = None
    arguments: dict[str, object]


class LLMResponse(BaseModel):
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    output_items: list[dict] = Field(
        default_factory=list,
        repr=False,
    )