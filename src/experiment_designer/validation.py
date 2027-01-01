from experiment_designer.state import ExperimentState

from experiment_designer.tools.update_experiment_state import (
    update_experiment_state,
)

from experiment_designer.tools.executor import execute_tool

from experiment_designer.llm_response import LLMResponse, ToolCall
from experiment_designer.tools.registry import get_tool

state = ExperimentState(
    assignment_unit="agencia",
    assignment_unit_count=29,
)


state_v2 = update_experiment_state(
    state,
    {
        "measurement_unit": "vendedor",
        "target_relative_change": 0.05,
    },
)

print(state_v2.model_dump(exclude_unset=True))

state_v3 = update_experiment_state(
    state_v2,
    {"target_relative_change": 0.08},
)

print(state_v3.model_dump(exclude_unset=True))

state_v4 = update_experiment_state(
    state_v3,
    {"target_relative_change": None},
)

print(state_v4.model_dump(exclude_unset=True))


import json

from experiment_designer.tools.schemas import (
    get_experiment_tools,
)

tools = get_experiment_tools()

print(json.dumps(tools, indent=2))

response = LLMResponse(
    text="",
    tool_calls=[
        ToolCall(
            call_id="call_001",
            namespace="experiment",
            name="update_experiment_state",
            arguments={
                "changes": {
                    "assignment_unit_count": 29
                }
            },
        )
    ],
)

current_state = ExperimentState(
    assignment_unit="agencia"
)

for tool_call in response.tool_calls:

    print("Result_pre_tool_execution:", current_state.model_dump(exclude_unset=True))

    current_state, result = execute_tool(
        call=tool_call,
        state=current_state,
    )
    
    print("Tool:", tool_call.name)
    print("Result:", result)

print(current_state.model_dump(exclude_unset=True))