"""A conformance kit: behavioural checks that any capability implementation can be run through.

A check is an async function taking a factory `make` and raising AssertionError on failure. The
factory builds the implementation under test:

    execution      make(handler)
    knowledge      make(records)
    context        make(allowed_keys, token_budget=None)
    memory         make(ttl_seconds=None, max_items=None, clock=time.monotonic)
    tools          make(grants); the result also has register(name, fn, required=())
    orchestration  make(needs_approval)
    governance     make(grants, states=None, approvers=None)
    observability  make()
    evaluation     make()
    learning       make(); the result also has an `applied` list

    results = await run_checks("memory", my_memory_factory)
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

CheckFn = Callable[[Callable], Awaitable[None]]


@dataclass(frozen=True)
class Check:
    capability: str
    name: str
    run: CheckFn


@dataclass(frozen=True)
class CheckResult:
    capability: str
    name: str
    passed: bool
    error: str | None = None


CHECKS: list[Check] = []


def check(capability: str) -> Callable[[CheckFn], CheckFn]:
    def register(fn: CheckFn) -> CheckFn:
        CHECKS.append(Check(capability, fn.__name__.removeprefix("check_"), fn))
        return fn
    return register


def checks_for(capability: str) -> list[Check]:
    return [c for c in CHECKS if c.capability == capability]


async def run_check(item: Check, make: Callable) -> CheckResult:
    try:
        await item.run(make)
    except Exception as exc:  # noqa: BLE001 - any failure is a failed check, reported with its type
        return CheckResult(item.capability, item.name, False, f"{type(exc).__name__}: {exc}")
    return CheckResult(item.capability, item.name, True)


async def run_checks(capability: str, make: Callable) -> list[CheckResult]:
    return [await run_check(item, make) for item in checks_for(capability)]
