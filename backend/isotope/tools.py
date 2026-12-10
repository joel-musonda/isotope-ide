"""Stage B: the three read-only tools.

Every tool works inside one project root. Paths from the model are resolved
(following symlinks) and rejected if they land outside that root. Tools return
plain strings for the model, or raise ToolError with a message the model can
act on.
"""

from pathlib import Path

MAX_FILE_BYTES = 200_000
MAX_LIST_ENTRIES = 200
MAX_SEARCH_MATCHES = 50
MAX_EXCERPT_CHARS = 200
# Directories that are almost never useful to search and can be huge.
SKIPPED_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}


class ToolError(Exception):
    """A problem the model caused or can work around, such as a missing file."""


def resolve_in_root(root: Path, path: str) -> Path:
    """Turn a model-supplied path into an absolute path inside root."""
    root = root.resolve()
    target = (root / path).resolve()
    if not target.is_relative_to(root):
        raise ToolError(f"Path '{path}' is outside the project directory.")
    return target


def _relative(root: Path, target: Path) -> str:
    rel = target.relative_to(root.resolve()).as_posix()
    return rel or "."


def _read_text(target: Path) -> str:
    """Read a UTF-8 text file, rejecting binaries and very large files."""
    if target.stat().st_size > MAX_FILE_BYTES:
        raise ToolError(f"File is larger than {MAX_FILE_BYTES} bytes; not reading it.")
    try:
        data = target.read_bytes()
    except OSError as e:
        raise ToolError(f"Could not read file: {e.strerror}.") from e
    if b"\x00" in data:
        raise ToolError("Unsupported file type: file looks binary.")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ToolError("Unsupported file type: file is not UTF-8 text.") from e


def list_directory(root: Path, path: str = ".") -> str:
    target = resolve_in_root(root, path)
    if not target.exists():
        raise ToolError(f"Directory '{path}' does not exist.")
    if not target.is_dir():
        raise ToolError(f"'{path}' is a file, not a directory. Use read_file instead.")
    try:
        children = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name))
    except OSError as e:
        raise ToolError(f"Could not list directory: {e.strerror}.") from e

    lines = [c.name + "/" if c.is_dir() else c.name for c in children[:MAX_LIST_ENTRIES]]
    if len(children) > MAX_LIST_ENTRIES:
        lines.append(f"... {len(children) - MAX_LIST_ENTRIES} more entries not shown")
    header = f"Contents of {_relative(root, target)}:"
    return header + "\n" + ("\n".join(lines) if lines else "(empty)")


def read_file(root: Path, path: str) -> str:
    target = resolve_in_root(root, path)
    if not target.exists():
        raise ToolError(f"File '{path}' does not exist.")
    if not target.is_file():
        raise ToolError(f"'{path}' is a directory, not a file. Use list_directory instead.")
    text = _read_text(target)
    # Line numbers let the model cite exact locations in its answer.
    numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(text.splitlines(), 1))
    return f"File {_relative(root, target)}:\n{numbered}"


def search_files(root: Path, query: str, path: str = ".") -> str:
    target = resolve_in_root(root, path)
    if not target.is_dir():
        raise ToolError(f"Directory '{path}' does not exist.")

    needle = query.lower()
    matches: list[str] = []
    truncated = False
    for file in sorted(target.rglob("*")):
        rel_parts = file.relative_to(target).parts
        if any(part in SKIPPED_DIRS for part in rel_parts) or not file.is_file():
            continue
        # rglob can follow a symlink out of the project; skip anything that resolves outside.
        if not file.resolve().is_relative_to(root.resolve()):
            continue
        try:
            text = _read_text(file)
        except ToolError:
            continue  # Skip binary, huge, or unreadable files silently while searching.
        for line_no, line in enumerate(text.splitlines(), 1):
            if needle in line.lower():
                if len(matches) == MAX_SEARCH_MATCHES:
                    truncated = True
                    break
                excerpt = line.strip()[:MAX_EXCERPT_CHARS]
                matches.append(f"{_relative(root, file)}:{line_no}: {excerpt}")
        if truncated:
            break

    if not matches:
        return f"No matches for '{query}' under {_relative(root, target)}."
    if truncated:
        matches.append(f"... stopped after {MAX_SEARCH_MATCHES} matches; narrow the query or path")
    return "\n".join(matches)
