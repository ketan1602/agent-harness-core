"""FailureClassifier — categorises errors and surfaces harness fix recommendations."""
import pytest

from harness_core.failure_classifier import FailureCategory, FailureClassifier


@pytest.fixture
def classifier():
    return FailureClassifier()


def test_contract_violation_maps_to_contract_category(classifier):
    report = classifier.classify("run-1", "ContractViolationError", "missing field query")
    assert report.category == FailureCategory.CONTRACT


def test_circuit_open_error_maps_to_circuit_open(classifier):
    report = classifier.classify("run-1", "CircuitOpenError", "circuit open")
    assert report.category == FailureCategory.CIRCUIT_OPEN


def test_authority_violation_maps_to_authority(classifier):
    report = classifier.classify("run-1", "AuthorityViolationError", "insufficient authority")
    assert report.category == FailureCategory.AUTHORITY


def test_permission_error_maps_to_tool_permission(classifier):
    report = classifier.classify("run-1", "PermissionError", "tool not allowed")
    assert report.category == FailureCategory.TOOL_PERMISSION


def test_unknown_error_maps_to_unknown(classifier):
    report = classifier.classify("run-1", "SomeWeirdException", "unexpected")
    assert report.category == FailureCategory.UNKNOWN


def test_report_includes_recommendation(classifier):
    report = classifier.classify("run-1", "ContractViolationError", "err")
    assert len(report.recommendation) > 10


def test_report_as_dict_has_expected_keys(classifier):
    report = classifier.classify("run-1", "TimeoutError", "timed out")
    d = report.as_dict()
    assert set(d.keys()) == {"run_id", "category", "error_type", "error", "recommendation"}
