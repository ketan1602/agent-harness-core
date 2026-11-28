"""Public surface, configuration errors and codec round trips of the Postgres store."""

import dataclasses
import re

import pytest

from harness_core.engine import ports
from harness_core.engine.models import Budget, Lease, Run, Signal, Step, Timer, Usage, Wait
from harness_core.engine.stores.postgres import (
    DSN_ENV,
    PostgresStore,
    events,
    journal,
    leases,
    outbox,
    resolve_dsn,
    runs,
)
from harness_core.engine.stores.postgres.codec import RUN_COLS, run_params, to_model, to_run


def _public(cls) -> set[str]:
    return {n for n, v in vars(cls).items() if not n.startswith("_") and callable(v)}


def test_store_implements_every_port_method():
    wanted = _public(ports.Store) | _public(ports.LeaseStore)
    assert wanted and wanted <= _public_with_bases(PostgresStore)


def _public_with_bases(cls) -> set[str]:
    return {n for k in cls.__mro__ for n in _public(k)}


def test_missing_dsn_is_a_loud_error_naming_the_variable(monkeypatch):
    monkeypatch.delenv(DSN_ENV, raising=False)
    assert DSN_ENV == "HARNESS_ENGINE_DATABASE_URL"
    with pytest.raises(RuntimeError, match="HARNESS_ENGINE_DATABASE_URL"):
        PostgresStore()
    with pytest.raises(RuntimeError, match="HARNESS_ENGINE_DATABASE_URL"):
        resolve_dsn("")


def test_dsn_comes_from_the_argument_or_the_environment_and_is_never_echoed(monkeypatch):
    monkeypatch.setenv(DSN_ENV, "env-dsn-value")
    assert resolve_dsn() == "env-dsn-value" and resolve_dsn("arg-dsn") == "arg-dsn"
    assert PostgresStore()._dsn == "env-dsn-value"  # construction opens no connection


def test_run_codec_round_trips_every_column():
    run = Run(
        "r1", "o", "a", "wf", "running", "why", "p0", 2, Budget(3, 4, 5.0, 6.0), Usage(1, 2, 3.0),
        7.0, 8.0, "dk", "caller", "corr", 9, 10.0, 11.0,
    )  # fmt: skip
    params = run_params(run)
    assert set(params) == set(RUN_COLS)
    assert to_run(params) == run


@pytest.mark.parametrize(
    "record",
    [
        Step("r", 1, "n", "k", True, "completed", "ref", "h", 2, "e", 1.0, 2.0),
        Wait("w", "r", "event", "t", "req", 5.0, "fail", "pending", None, None, 1.0),
        Signal("s", "r", "n", "ref", True, 3.0),
        Timer("t", "r", 4.0, "wait_timeout", True),
        Lease("r", "w", 3, 9.0),
    ],
)
def test_record_codec_round_trips(record):
    assert to_model(type(record), dataclasses.asdict(record)) == record


@pytest.mark.parametrize("module", [events, journal, leases, outbox, runs])
def test_every_named_placeholder_is_a_column_or_a_known_parameter(module):
    """Upsert statements name their parameters: each must be supplied by a model field."""
    known = set(RUN_COLS) | {"fence", "now", "o", "s", "w", "ttl", "lim", "y"}
    for model in (Step, Wait, Signal, Timer, Lease):
        known |= {f.name for f in dataclasses.fields(model)}
    for name, value in vars(module).items():
        if isinstance(value, str) and name.startswith("_"):
            assert set(re.findall(r"%\((\w+)\)s", value)) <= known, (module.__name__, name)
