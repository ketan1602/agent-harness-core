"""The closed set of plugin kinds and the structural check each kind's plugin must pass.

Four kinds reuse a port that already exists in the kernel (`Provider.complete`,
`SandboxProvider.create`, the approval `Prompter.ask` as the channel to a human, and the
`SkillIndex` read surface). Core had no trigger-source port, so `poll` is the minimal one.
A check is "these methods are callable on the plugin" (a class or an instance), because the
ports are method-only and a class cannot pass `isinstance` against a Protocol with data members."""

from __future__ import annotations

PREFIX = "harness_core.plugins"

# kind -> methods a plugin must expose (the port it stands for is named beside each)
REQUIRED: dict[str, tuple[str, ...]] = {
    "channel": ("ask",),  # kernel.approvals.prompt.Prompter
    "provider": ("complete",),  # kernel.protocols.Provider
    "sandbox": ("create",),  # kernel.sandboxes.protocol.SandboxProvider
    "skill_source": ("catalog", "body"),  # kernel.skills.index.SkillIndex read surface
    "trigger_source": ("poll",),  # new: poll() -> list of pending trigger events
}

# kind -> built-ins as lazy "module:attr" (imported only when that name is resolved)
BUILTINS: dict[str, dict[str, str]] = {
    "channel": {
        "cli": "harness_core.kernel.approvals.prompt:CliPrompter",
        "callback": "harness_core.kernel.approvals.prompt:CallbackPrompter",
    },
    "provider": {"openai-compat": "harness_core.kernel.provider.provider:OpenAICompatProvider"},
    "sandbox": {"docker": "harness_core.kernel.sandboxes.docker:DockerProvider"},
    "skill_source": {"directory": "harness_core.kernel.skills.index:SkillIndex"},
    "trigger_source": {},
}


def group(kind: str) -> str:
    return f"{PREFIX}.{kind}"
