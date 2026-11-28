"""Prompters: callback flows, the CLI prompter with real timeouts, and the safe argument summary."""

import io
import threading

from harness_core.kernel.approvals import ApprovalPrompt, CallbackPrompter, CliPrompter
from harness_core.kernel.approvals.prompt import build_prompt

SECRETS = ("sk-abcdef123456", "hunter two", "abcdefgh12345678", "s3cr3t value")
ARGS = {
    "api_key": "sk-abcdef123456",
    "nested": {"password": "hunter two", "ok": 1},
    "cmd": "curl -H 'Authorization: Bearer abcdefgh12345678'",
    "note": "token=s3cr3t value",
    "table": "users",
}


def prompt(**kw):
    return build_prompt("r1", "drop_table", "irreversible_write", {"table": "users"}, **kw)


class BlockingStream:
    """readline blocks until released, like a terminal nobody is typing into."""

    def __init__(self):
        self.release = threading.Event()

    def readline(self):
        self.release.wait()
        return ""


def cli(text):
    out = io.StringIO()
    return CliPrompter(io.StringIO(text), out), out


def test_callback_prompter_returns_each_answer_and_gets_the_prompt_and_timeout():
    seen = []
    for answer in ("grant", "deny", "timeout"):
        p = CallbackPrompter(lambda s, t, a=answer: seen.append((s.request_id, t)) or a)
        assert p.ask(prompt(), 12.5) == answer
    assert seen == [("r1", 12.5)] * 3


def test_prompt_is_frozen_and_carries_the_rule():
    p = prompt(rule="ask: drop_table")
    assert isinstance(p, ApprovalPrompt) and p.rule == "ask: drop_table" and p.risk
    assert prompt().rule is None


def test_secrets_in_arguments_never_appear_in_the_summary():
    p = build_prompt("r1", "t", "read", ARGS, rule="token=s3cr3t value")
    for secret in SECRETS:
        assert secret not in repr(p)
    assert "users" in p.arguments


def test_summary_is_truncated():
    p = build_prompt("r1", "t", "read", {"blob": "x" * 5000})
    assert len(p.arguments) < 300 and "truncated" in p.arguments


def test_cli_prompter_grants_only_on_explicit_yes():
    for text in ("y\n", "YES\n", "  yes  \n"):
        p, out = cli(text)
        assert p.ask(prompt(), 2) == "grant"
        assert "drop_table" in out.getvalue() and "Approve? [y/N]" in out.getvalue()


def test_cli_prompter_denies_no_junk_empty_and_eof():
    for text in ("n\n", "no\n", "maybe\n", "\n", "yy\n", "", "ok\n"):
        p, _ = cli(text)
        assert p.ask(prompt(), 2) == "deny", text


def test_cli_prompter_times_out_without_busy_waiting():
    stream = BlockingStream()
    p = CliPrompter(stream, io.StringIO())
    try:
        assert p.ask(prompt(), 0.05) == "timeout"
    finally:
        stream.release.set()


def test_cli_prompter_discards_a_late_answer_to_an_earlier_question():
    class Late:
        def __init__(self):
            self.gate, self.lines = threading.Semaphore(0), ["y\n", "n\n"]

        def readline(self):
            self.gate.acquire()
            return self.lines.pop(0) if self.lines else ""

    stream = Late()
    p = CliPrompter(stream, io.StringIO())
    assert p.ask(prompt(), 0.05) == "timeout"
    stream.gate.release()  # the stale "y" arrives after the timeout
    threading.Event().wait(0.1)
    assert p.ask(prompt(), 0.05) == "timeout"  # stale "y" was discarded, not accepted
    stream.gate.release()
    assert p.ask(prompt(), 2) == "deny"


def test_cli_output_never_shows_a_secret():
    p, out = cli("n\n")
    p.ask(build_prompt("r1", "t", "read", ARGS), 2)
    for secret in SECRETS:
        assert secret not in out.getvalue()
