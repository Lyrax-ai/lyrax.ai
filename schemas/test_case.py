from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class ToleranceRule(BaseModel):
    mode: Literal["exact", "numeric_tolerance"] = "exact"
    absolute: float = Field(default=0.0, ge=0)
    relative: float = Field(default=0.0, ge=0)

    @model_validator(mode="after")
    def validate_tolerance(self):
        if self.mode == "exact" and (
            self.absolute != 0 or self.relative != 0
        ):
            raise ValueError(
                "Exact comparison cannot define numeric tolerances."
            )
        return self


class TestCase(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=2)
    capability: str = Field(min_length=1)

    input: Any
    expected_output: Any

    tool_name: str | None = None

    tolerance: ToleranceRule = Field(
        default_factory=ToleranceRule
    )

    repeatable: bool = False
    repeat_count: int = Field(default=1, ge=1, le=5)

    @model_validator(mode="after")
    def validate_repeatability(self):
        if not self.repeatable and self.repeat_count != 1:
            raise ValueError(
                "repeat_count must be 1 unless repeatable is enabled."
            )

        if self.repeatable and self.repeat_count < 2:
            raise ValueError(
                "Repeatable test cases require at least two runs."
            )

        return self