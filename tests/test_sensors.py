"""SensorRunner — evidence-based completion checks."""
import pytest

from harness_core.sensors import SensorRunner


@pytest.fixture
def sensors():
    runner = SensorRunner()

    @runner.register("always_passes")
    def _pass(output):
        return True

    return runner


async def test_passing_sensor_produces_passed_result(sensors):
    results = await sensors.run_all({"answer": "42"})
    assert len(results) == 1
    assert results[0].passed is True
    assert results[0].name == "always_passes"


async def test_failing_sensor_produces_failed_result():
    runner = SensorRunner()

    @runner.register("always_fails")
    def _fail(output):
        return False

    results = await runner.run_all({"answer": "42"})
    assert results[0].passed is False


async def test_raising_sensor_is_caught_and_marked_failed():
    runner = SensorRunner()

    @runner.register("raises")
    def _raise(output):
        raise ValueError("sensor boom")

    results = await runner.run_all({})
    assert results[0].passed is False
    assert "sensor boom" in results[0].evidence


async def test_async_sensor_is_supported():
    runner = SensorRunner()

    @runner.register("async_check")
    async def _check(output):
        return "answer" in output

    results = await runner.run_all({"answer": "42"})
    assert results[0].passed is True


async def test_sensors_passed_false_when_any_fail():
    runner = SensorRunner()

    @runner.register("ok")
    def _ok(output):
        return True

    @runner.register("fail")
    def _fail(output):
        return False

    results = await runner.run_all({})
    assert runner.sensors_passed(results) is False


async def test_no_sensors_returns_empty_and_passes():
    runner = SensorRunner()
    results = await runner.run_all({"answer": "42"})
    assert results == []
    assert runner.sensors_passed(results) is True
