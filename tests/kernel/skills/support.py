"""Helpers for the skills tests: write a valid skill directory and return its pin."""

import hashlib
from pathlib import Path


def make_skill(
    root: Path, name: str, body="Do the thing.", desc="Does a thing", extra="", files=None
):
    """Create `<root>/<name>/SKILL.md` (+ files: relative path -> text/bytes); return the pin."""
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    text = f"---\nname: {name}\ndescription: {desc}\n{extra}---\n{body}\n"
    (folder / "SKILL.md").write_text(text)
    for rel, content in (files or {}).items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        data = content if isinstance(content, bytes) else content.encode()
        target.write_bytes(data)
    return hashlib.sha256(text.encode()).hexdigest()
