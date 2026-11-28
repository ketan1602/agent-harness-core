# Resolved-path checks (resolution is computed by Python; Rego only enforces).
package harness.policy

import rego.v1

# --- resolved paths (computed by Python; Rego only enforces) ---
resolved_rel(e) := array.slice(split(e.path, "/"), count(root_segs), count(split(e.path, "/"))) if {
	not e.escapes
	is_string(e.path)
}

deny_hit_resolved(parts) if {
	some i in numbers.range(1, count(parts))
	some pat in input.rules.deny_paths
	n := count(split(pat, "/"))
	n <= i
	glob.match(lower(pat), ["/"], concat("/", array.slice([lower(p) | some p in parts], i - n, i)))
}

path_violation if {
	input.rules.root
	not input.resolved_paths
	count(candidates) > 0
}

path_violation if {
	input.rules.root
	some e in input.resolved_paths
	e.escapes
}

path_violation if {
	input.rules.root
	some e in input.resolved_paths
	deny_hit_resolved(resolved_rel(e))
}
