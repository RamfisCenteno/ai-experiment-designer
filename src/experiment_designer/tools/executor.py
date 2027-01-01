from ..llm_response import ToolCall
from ..state import ExperimentState
from .registry import get_tool


def execute_tool(
    call: ToolCall,
    state: ExperimentState,
) -> tuple[ExperimentState, object]:

    spec = get_tool(call.namespace, call.name)

    parsed = spec.args_model.model_validate(call.arguments)

    kwargs = parsed.model_dump(exclude_unset=True)

    if "state" in kwargs:
        raise ValueError("state is a reserved argument")

    if spec.updates_state:

        updated = spec.function(
            state=state,
            **kwargs,
        )

        if not isinstance(updated, ExperimentState):
            raise TypeError("Expected ExperimentState")

        return updated, updated.model_dump(exclude_unset=True)

    result = spec.function(**kwargs)

    return state, result