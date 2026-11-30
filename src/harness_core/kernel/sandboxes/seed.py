"""The one-time seed of task files into a fresh sandbox, as a single tar. Secrets and bulk never go
in: `.env` and `.env.*`, VCS and virtualenv directories, caches, symlinks and anything that is not
a regular file. After the seed the sandbox workspace is the only copy that matters."""

from __future__ import annotations

import io
import os
import tarfile
from pathlib import Path

SKIP = frozenset(
    {".env", ".git", "__pycache__", ".venv", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
)


def _wanted(name: str) -> bool:
    return name not in SKIP and not name.startswith(".env.")


def _info(root: Path, path: Path) -> tarfile.TarInfo:
    st = path.stat()
    info = tarfile.TarInfo(path.relative_to(root).as_posix())
    info.size, info.mtime, info.uid, info.gid = st.st_size, int(st.st_mtime), 0, 0
    info.mode = 0o755 if st.st_mode & 0o100 else 0o644
    return info


def seed_archive(root: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for d, dirs, names in os.walk(root):  # followlinks=False: symlinked dirs are not entered
            dirs[:] = sorted(x for x in dirs if _wanted(x) and not Path(d, x).is_symlink())
            for n in sorted(names):
                p = Path(d, n)
                if _wanted(n) and p.is_file() and not p.is_symlink():
                    with p.open("rb") as fh:
                        tar.addfile(_info(root, p), fh)
    return buf.getvalue()
