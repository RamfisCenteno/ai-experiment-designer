from ..state import ExperimentState


def get_update_state_schema() -> dict:

    return {
        "type": "function",
        "name": "update_experiment_state",
        "description": (
            "Update confirmed information about the experiment. "
            "Only include fields explicitly confirmed by the user. "
            "Do not update tentative ideas or hypothetical scenarios. "
            "Use null only when the user explicitly requests removal. "
            "Express relative changes as fractions, e.g. 5% as 0.05."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "changes": ExperimentState.model_json_schema()
            },
            "required": ["changes"],
            "additionalProperties": False,
        },
        "strict": False,
    }

def get_experiment_tools() -> list[dict]:

    return [
        {
            "type": "namespace",
            "name": "experiment",
            "description": (
                "Tools for managing experimental designs."
            ),
            "tools": [
                get_update_state_schema(),
            ],
        }
    ]