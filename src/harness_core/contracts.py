
from pydantic import BaseModel, ValidationError


class ContractViolationError(Exception):
    def __init__(self, direction: str, errors: list[str]) -> None:
        self.direction = direction
        self.errors = errors
        super().__init__(f"Contract violation on {direction}: {'; '.join(errors)}")


class ContractValidator:
    def __init__(
        self,
        input_schema: type[BaseModel],
        output_schema: type[BaseModel],
    ) -> None:
        self._input_schema = input_schema
        self._output_schema = output_schema

    @property
    def input_schema_name(self) -> str:
        return self._input_schema.__name__

    def validate_input(self, data: dict) -> BaseModel:
        """Parse and validate input. Raises ContractViolationError on failure."""
        try:
            return self._input_schema.model_validate(data)
        except ValidationError as e:
            raise ContractViolationError("input", [str(err) for err in e.errors()])

    def validate_output(self, data: dict) -> BaseModel:
        """Parse and validate output. Raises ContractViolationError on failure."""
        try:
            return self._output_schema.model_validate(data)
        except ValidationError as e:
            raise ContractViolationError("output", [str(err) for err in e.errors()])
