# Lexical path checks: candidates, tails, normalisation under root.
package harness.policy

import rego.v1

# --- paths: candidates, tails, lexical normalisation under root ---
candidates contains v if {
	some k in path_keys
	v := input.arguments[k]
	is_string(v)
}

candidates contains v if {
	some k in path_keys
	some v in input.arguments[k]
	is_array(input.arguments[k])
	is_string(v)
}

candidates contains v if {
	is_array(input.arguments.argv)
	some v in input.arguments.argv
	is_string(v)
}

tails contains substring(a, i + 1, -1) if {
	some a in candidates
	i := indexof(a, "=")
	i >= 0
}

tails contains a if {
	some a in candidates
	not startswith(a, "-")
}

root_segs := split(trim_right(input.rules.root, "/"), "/")

# segments below root; undefined when an absolute tail is outside root
rel_segs(tail) := segs if {
	startswith(tail, "/")
	all := split(tail, "/")
	n := count(root_segs)
	count(all) >= n
	array.slice(all, 0, n) == root_segs
	segs := array.slice(all, n, count(all))
}

rel_segs(tail) := split(tail, "/") if not startswith(tail, "/")

step(seg) := 0 if seg in {"", "."}

step(seg) := -1 if seg == ".."

step(seg) := 1 if not seg in {"", ".", ".."}

depth(segs, i) := sum([step(segs[k]) | some k in numbers.range(0, i)])

# surviving (non-cancelled) segments, lower-cased, in order
norm_parts(segs) := [lower(segs[i]) |
	some i, _ in segs
	step(segs[i]) == 1
	every j in numbers.range(i, count(segs) - 1) {
		depth(segs, j) >= depth(segs, i)
	}
]

path_violation if {
	input.rules.root
	some t in tails
	contains(t, "\u0000")
}

path_violation if {
	input.rules.root
	some t in tails
	not rel_segs(t)
}

path_violation if {
	input.rules.root
	some t in tails
	segs := rel_segs(t)
	some i, _ in segs
	depth(segs, i) < 0
}

path_violation if {
	input.rules.root
	some t in tails
	segs := rel_segs(t)
	count(segs) > 0
	not escapes(segs)
	some part in norm_parts(segs)
	some pat in input.rules.deny_paths
	glob.match(lower(pat), ["/"], part)
}

escapes(segs) if {
	some i, _ in segs
	depth(segs, i) < 0
}
