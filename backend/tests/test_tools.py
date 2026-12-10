import os
from pathlib import Path

import pytest

from isotope.schemas import ValidationError, validate_tool_call
from isotope.tools import ToolError, list_directory, read_file, search_files


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.js").write_text("const port = 3000;\nfunction start() {}\n")
    (root / "README.md").write_text("# Demo\nStart with npm start\n")
    (root / "logo.png").write_bytes(b"\x89PNG\x00\x00binary")
    (root / "node_modules" / "dep").mkdir(parents=True)
    (root / "node_modules" / "dep" / "index.js").write_text("const port = 1;\n")
    (tmp_path / "secret.txt").write_text("port secret outside the project\n")
    return root


def test_list_directory_shows_dirs_first(project):
    out = list_directory(project, ".")
    assert out.splitlines() == ["Contents of .:", "node_modules/", "src/", "README.md", "logo.png"]


def test_read_file_numbers_lines(project):
    out = read_file(project, "src/app.js")
    assert "1: const port = 3000;" in out
    assert "2: function start() {}" in out


def test_search_skips_node_modules_and_binaries(project):
    out = search_files(project, "PORT", ".")
    assert out == "src/app.js:1: const port = 3000;"


@pytest.mark.parametrize(
    "call, message",
    [
        (lambda r: read_file(r, "../secret.txt"), "outside the project"),
        (lambda r: read_file(r, "/etc/passwd"), "outside the project"),
        (lambda r: list_directory(r, ".."), "outside the project"),
        (lambda r: search_files(r, "port", "../"), "outside the project"),
        (lambda r: read_file(r, "missing.js"), "does not exist"),
        (lambda r: read_file(r, "src"), "is a directory"),
        (lambda r: list_directory(r, "README.md"), "is a file"),
        (lambda r: read_file(r, "logo.png"), "Unsupported file type"),
    ],
)
def test_tool_errors(project, call, message):
    with pytest.raises(ToolError, match=message):
        call(project)


def test_symlink_escape_is_rejected(project):
    os.symlink(project.parent / "secret.txt", project / "link.txt")
    with pytest.raises(ToolError, match="outside the project"):
        read_file(project, "link.txt")
    assert search_files(project, "outside the project", ".") == (
        "No matches for 'outside the project' under .."
    )


def test_validation_accepts_good_arguments():
    assert validate_tool_call("search_files", {"query": "port", "path": "."}) == {
        "query": "port",
        "path": ".",
    }


@pytest.mark.parametrize(
    "name, args, message",
    [
        ("write_file", {"path": "a"}, "Unknown tool"),
        ("read_file", "a.js", "JSON object"),
        ("read_file", {}, "Missing required argument 'path'"),
        ("read_file", {"path": 3}, "must be a string"),
        ("read_file", {"path": "  "}, "must not be empty"),
        ("read_file", {"path": "a", "mode": "w"}, "Unknown argument"),
        ("search_files", {"query": "x"}, "Missing required argument 'path'"),
    ],
)
def test_validation_rejects_bad_requests(name, args, message):
    with pytest.raises(ValidationError, match=message):
        validate_tool_call(name, args)
