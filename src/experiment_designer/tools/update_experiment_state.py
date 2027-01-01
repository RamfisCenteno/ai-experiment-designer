from ..state import ExperimentState


def update_experiment_state(
    state: ExperimentState,
    changes: dict[str, object],
) -> ExperimentState:

    patch = ExperimentState.model_validate(changes)

    current_data = state.model_dump(exclude_unset=True)
    updated_data = patch.model_dump(exclude_unset=True)

    merged_data = current_data | updated_data

    return ExperimentState.model_validate(merged_data)