from pydantic import BaseModel, ConfigDict, Field


class ExperimentState(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
        str_strip_whitespace=True,
        str_min_length=1,
        allow_inf_nan=False,
    )

    business_objective: str | None = None
    primary_metric: str | None = None
    target_relative_change: float | None = None

    assignment_unit: str | None = None
    measurement_unit: str | None = None

    assignment_unit_count: int | None = Field(
        default=None,
        gt=0,
    )