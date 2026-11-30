"""Built-in dangerous patterns: allowed only with an approval, never silently by an allow rule.

Row: (id, category, regex[, view]). Same views as hardline_data.py. Hardline is checked first, so
a call matching both is refused rather than asked.
"""

_FETCH = r"(?:curl|wget|fetch)"
_INFRA = (
    r"^(?:kubectl(?: \S+)* delete|helm (?:uninstall|delete)|terraform destroy"
    r"|docker (?:rmi?|(?:system|volume|image|container|network) prune))(?: |$)"
)
_INTERP = r"(?:python3?|perl|ruby|node|bash|sh|zsh|dash|ksh|fish)"

DANGER_ROWS = {
    "shell": [
        ("shell.rm", "deletion", r"^rm(?: |$)"),
        ("shell.remove_other", "deletion", r"^(?:rmdir|shred|unlink|truncate)(?: |$)"),
        (
            "shell.find_delete",
            "deletion",
            r"^find(?: \S+)* -(?:delete|exec(?:dir)? (?:\S*/)?rm)(?: |$)",
        ),
        ("shell.git_push", "vcs_remote_write", r"^git push(?: |$)"),
        ("shell.git_reset_hard", "vcs_history_loss", r"^git reset(?: \S+)* --hard(?: |$)"),
        ("shell.git_clean", "vcs_history_loss", r"^git clean(?: \S+)* (?:-\w*f\w*|--force)(?: |$)"),
        ("shell.git_branch_delete", "vcs_history_loss", r"^git branch(?: \S+)* -D(?: |$)"),
        (
            "shell.pipe_to_interpreter",
            "remote_code_exec",
            rf"^{_FETCH}\b.*\| {_INTERP}(?: |$)",
            "pipe",
        ),
        (
            "shell.substitute_fetch",
            "remote_code_exec",
            rf"(?:^|[\s;&|(])(?:ba|z|da)?sh\s+(?:-\w*c\s+)?[\"']?(?:\$\(|<\()\s*{_FETCH}\b",
            "raw",
        ),
        ("shell.chmod_chown", "permissions", r"^(?:chmod|chown|chgrp)(?: |$)"),
        ("shell.dd", "disk_write", r"^dd(?: |$)"),
        ("shell.power", "system_state", r"^(?:shutdown|reboot|halt|poweroff)(?: |$)"),
        (
            "shell.infra_delete",
            "infrastructure_delete",
            _INFRA,
        ),
    ],
    "sql": [
        ("sql.drop", "schema_destroy", r"^DROP\b"),
        ("sql.truncate", "data_destroy", r"^TRUNCATE\b"),
        ("sql.alter_drop", "schema_destroy", r"^ALTER\b.*\bDROP\b"),
        ("sql.delete_without_where", "data_destroy", r"^DELETE\b(?!.*\bWHERE\b)"),
        ("sql.update_without_where", "data_destroy", r"^UPDATE\b(?!.*\bWHERE\b)"),
        ("sql.grant_revoke", "privilege_change", r"^(?:GRANT|REVOKE)\b"),
        ("sql.dynamic", "dynamic_sql", r"^(?:EXECUTE|EXEC|PREPARE)\b"),
    ],
}
