# Harness policy. Mirrors harness_core.kernel.policy.decide.decide().
# input: {tool, arguments, risk, rules: {allow, ask, deny, deny_paths, root}}
#   rule = {tool, argv_prefix?}; root (optional) must already be an absolute, resolved path.
# Order: deny rule / path violation -> deny; no allow/ask rule -> deny;
#   irreversible, ask rule or shell syntax -> ask; else allow.
# Split: Python resolves symlinks, globs and `..` and sends input.resolved_paths =
#   [{tail, path, escapes, invalid}]; Rego enforces deny_paths and root-escape on those.
#   The lexical checks stay as defence in depth.
# Fail closed: root set, path-like arguments present, resolved_paths absent -> deny.
# Files in this directory form one package: decision.rego, lexical.rego, resolved.rego.
package harness.policy

import rego.v1

path_keys := {"path", "paths", "file", "filename", "dir", "directory", "cwd", "target", "source", "dest"}

shell_markers := {";", "|", "&", "`", "\n", "<", ">", "$("}

default decision := "deny"

decision := "deny" if deny_hit
else := "deny" if path_violation
else := "deny" if not listed
else := "ask" if needs_ask
else := "allow"

# --- rule matching: tool name and exact argv tokens ---
valid_argv := input.arguments.argv if {
	is_array(input.arguments.argv)
	count(input.arguments.argv) > 0
	every t in input.arguments.argv {
		is_string(t)
	}
}

matches(rule) if {
	rule.tool == input.tool
	object.get(rule, "argv_prefix", null) == null
}

matches(rule) if {
	rule.tool == input.tool
	prefix := rule.argv_prefix
	prefix != null
	count(prefix) <= count(valid_argv)
	array.slice(valid_argv, 0, count(prefix)) == prefix
}

deny_hit if {
	some r in input.rules.deny
	matches(r)
}

asked if {
	some r in input.rules.ask
	matches(r)
}

allowed if {
	some r in input.rules.allow
	matches(r)
}

listed if asked

listed if allowed

needs_ask if asked

needs_ask if input.risk == "irreversible_write"

needs_ask if {
	some tok in valid_argv
	some m in shell_markers
	contains(tok, m)
}
