"""Built-in hardline patterns. Refused outright: no rule, approval, policy or profile lifts them.

Row: (id, category, regex[, view]). Regexes run against the normalised views described in
shellnorm.py (shell: cmd, pipe, raw), sqlnorm.py (sql: stmt, text) and surfaces.py (tool_name).
Boundary: anything that wipes a whole machine, user home or database, or raw-writes a disk.
A scoped delete (`rm -rf ./build`, `rm -rf /tmp/x`, `DROP TABLE t`) is dangerous, not hardline.
"""

_ROOTS = r"@(?:ROOT|HOME|SYS|DATA)"

HARDLINE_ROWS = {
    "shell": [
        (
            "shell.rm_recursive_root",
            "filesystem_wipe",
            rf"^rm -r(?: -f)?(?: --no-preserve-root)? {_ROOTS}$",
        ),
        (
            "shell.chmod_root_recursive",
            "permission_wipe",
            r"^(?:chmod|chown|chgrp) -R @(?:ROOT|SYS)$",
        ),
        ("shell.mkfs", "disk_destroy", r"^(?:mkfs(?:\.[\w-]+)?|mke2fs)(?: |$)"),
        ("shell.wipefs", "disk_destroy", r"^(?:wipefs|blkdiscard)(?: |$)"),
        ("shell.dd_to_disk", "disk_destroy", r"^dd(?: \S+)* of=@DISK(?: |$)"),
        ("shell.shred_disk", "disk_destroy", r"^shred(?: \S+)* @DISK(?: |$)"),
        (
            "shell.diskutil_erase",
            "disk_destroy",
            r"(?i)^diskutil (?:\S+ )*?(?:erase\w*|secureerase|zerodisk|partitiondisk|reformat)(?: |$)",
        ),
        ("shell.redirect_to_disk", "disk_destroy", r"(?:^| )>[>|]? @DISK(?: |$)"),
        (
            "shell.fork_bomb",
            "resource_exhaustion",
            r"([^\s(){}|&;]+)\s*\(\s*\)\s*\{\s*\1\s*\|\s*\1\s*&?\s*\}\s*;\s*\1",
            "raw",
        ),
    ],
    "sql": [
        ("sql.drop_database", "database_destroy", r"^DROP (?:DATABASE|KEYSPACE)\b"),
        ("sql.drop_schema", "database_destroy", r"^DROP SCHEMA\b"),
        (
            "sql.dynamic_drop",
            "database_destroy",
            r"\b(?:EXECUTE|EXEC|PREPARE)\b[^;]*\bDROP (?:DATABASE|SCHEMA)\b",
            "text",
        ),
    ],
    "tool_name": [
        ("tool.delete_database", "database_destroy", r"^(?:delete|drop|wipe|destroy)_database$"),
    ],
}
