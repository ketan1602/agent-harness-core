import pytest
from pydantic import BaseModel

from harness_core.contracts import ContractValidator, ContractViolationError


class InputModel(BaseModel):
    name: str


class OutputModel(BaseModel):
    result: int


@pytest.fixture
def validator():
    return ContractValidator(InputModel, OutputModel)


def test_valid_input_passes(validator):
    validated = validator.validate_input({"name": "test"})
    assert validated.name == "test"


def test_missing_required_field_raises_ContractViolationError(validator):
    with pytest.raises(ContractViolationError):
        validator.validate_input({})


def test_wrong_type_raises_ContractViolationError(validator):
    with pytest.raises(ContractViolationError):
        validator.validate_output({"result": "not-an-int"})


def test_direction_field_is_input_or_output(validator):
    try:
        validator.validate_input({})
    except ContractViolationError as e:
        assert e.direction == "input"

    try:
        validator.validate_output({})
    except ContractViolationError as e:
        assert e.direction == "output"
