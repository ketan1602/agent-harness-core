# Run: opa test policy_rego -v
package harness.policy_test

import rego.v1

rules := {
	"allow": [
		{"tool": "shell", "argv_prefix": ["cat"]},
		{"tool": "shell", "argv_prefix": ["git", "status"]},
		{"tool": "shell", "argv_prefix": ["rm"]},
		{"tool": "read_file"},
	],
	"ask": [],
	"deny": [],
	"deny_paths": [".env*", ".git"],
	"root": "/ws",
}

sh(argv, risk) := {"tool": "shell", "arguments": {"argv": argv}, "risk": risk, "rules": rules, "resolved_paths": []}

d(inp) := x if {
	x := data.harness.policy.decision with input as inp
}

test_default_deny_unknown_tool if d({"tool": "other", "arguments": {}, "risk": "read", "rules": rules, "resolved_paths": []}) == "deny"

test_unlisted_program_denied if d(sh(["ls"], "read")) == "deny"

test_allow_read if d(sh(["git", "status"], "read")) == "allow"

test_irreversible_asks if d(sh(["rm", "src/a.py"], "irreversible_write")) == "ask"

test_deny_overrides_allow if d(object.union(sh(["git", "status"], "read"), {"rules": object.union(rules, {"deny": [{"tool": "shell", "argv_prefix": ["git", "status"]}]})})) == "deny"

test_chained_under_prefix_asks if d(sh(["git", "status", "&&", "rm", "-rf", "x"], "read")) == "ask"

test_embedded_semicolon_asks if d(sh(["git", "status", "a;rm x"], "read")) == "ask"

test_semicolon_in_prefix_token_denied if d(sh(["git", "status;rm x"], "read")) == "deny"

test_command_string_argv0_denied if d(sh(["git status && rm -rf x"], "read")) == "deny"

test_basename_not_matched if d(sh(["./git", "status"], "read")) == "deny"

test_denied_path_variants if {
	every a in [".env", "./.env", "src/../.env", ".ENV", "--file=.env", ".env.local", "/ws/.env", "/ws/src/../.git/config"] {
		d(sh(["cat", a], "read")) == "deny"
	}
}

test_escapes_denied if {
	every a in ["../outside", "/etc/passwd", "src/../../x", "/ws-evil/x", "a/b/../../../x"] {
		d(sh(["cat", a], "read")) == "deny"
	}
}

test_inside_paths_allowed if {
	every a in ["src/a.py", "./src/a.py", "src/../src/a.py", "/ws/src/a.py", "src/./a.py"] {
		d(sh(["cat", a], "read")) == "allow"
	}
}

test_cancelled_denied_segment_allowed if d(sh(["cat", ".git/../src/a.py"], "read")) == "allow"

test_file_tool_path_checked if {
	d({"tool": "read_file", "arguments": {"path": ".env"}, "risk": "read", "rules": rules, "resolved_paths": []}) == "deny"
	d({"tool": "read_file", "arguments": {"path": "src/a.py"}, "risk": "read", "rules": rules, "resolved_paths": []}) == "allow"
}

test_ask_rule_asks_even_for_read if {
	r := {"allow": [], "ask": [{"tool": "read_file"}], "deny": [], "deny_paths": [], "root": "/ws"}
	d({"tool": "read_file", "arguments": {"path": "src/a.py"}, "risk": "read", "rules": r, "resolved_paths": []}) == "ask"
}

test_no_root_skips_path_check if {
	r := object.remove(rules, ["root"])
	d({"tool": "shell", "arguments": {"argv": ["cat", "/etc/passwd"]}, "risk": "read", "rules": r, "resolved_paths": []}) == "allow"
}

test_missing_rules_denies if d({"tool": "shell", "arguments": {"argv": ["cat"]}, "risk": "read"}) == "deny"

rp(path, escapes) := {"tail": path, "path": path, "escapes": escapes, "invalid": false}

with_rp(argv, entries) := object.union(sh(argv, "read"), {"resolved_paths": entries})

test_resolved_denied_file if d(with_rp(["cat", "link"], [rp("/ws/.env", false)])) == "deny"

test_resolved_denied_dir_component if d(with_rp(["cat", "gitlink/config"], [rp("/ws/.git/config", false)])) == "deny"

test_resolved_escape if d(with_rp(["cat", "link"], [rp("/etc/passwd", true)])) == "deny"

test_resolved_clean_allowed if d(with_rp(["cat", "src/a.py"], [rp("/ws/src/a.py", false)])) == "allow"

test_resolved_root_itself_allowed if d(with_rp(["cat", "."], [rp("/ws", false)])) == "allow"

test_resolved_slash_pattern if {
	r := object.union(rules, {"deny_paths": ["src/secret*"]})
	i := object.union(with_rp(["cat", "x"], [rp("/ws/a/src/secret.txt", false)]), {"rules": r})
	d(i) == "deny"
}

test_resolved_missing_fails_closed if d({"tool": "shell", "arguments": {"argv": ["cat", "x"]}, "risk": "read", "rules": rules}) == "deny"
