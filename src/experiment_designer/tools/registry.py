from dataclasses import dataclass
from collections.abc import Callable

from pydantic import BaseModel, ConfigDict

from ..state import ExperimentState
from .update_experiment_state import update_experiment_state


class UpdateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    changes: ExperimentState


@dataclass(frozen=True)
class ToolSpec:
    function: Callable
    args_model: type[BaseModel]
    updates_state: bool = False


TOOL_REGISTRY = {
    ("experiment", "update_experiment_state"): ToolSpec(
        function=update_experiment_state,
        args_model=UpdateArgs,
        updates_state=True,
    ),
}


def get_tool(namespace: str | None, name: str) -> ToolSpec:

    key = (namespace, name)

    if key not in TOOL_REGISTRY:
        raise ValueError(f"Unknown tool: {key}")

    return TOOL_REGISTRY[key]