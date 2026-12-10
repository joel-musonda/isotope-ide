"""Stage C: tool schemas sent to the model, and validation of what it sends back.

The schemas tell the model what it may request. They do not enforce anything:
the model can still send a wrong tool name or bad arguments, so the harness
checks every request with validate_tool_call before running it.
"""

from typing import Any

MAX_ARG_CHARS = 500

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "list_directory",
        "description": (
            "List the files and subdirectories of a directory in the project. "
            "Directories end with '/'. Use '.' for the project root."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Directory path relative to the project root, e.g. '.' or 'src'.",
                }
            },
            "required": ["path"],
        },
    },
    {
        "name": "read_file",
        "description": (
            "Read a UTF-8 text file in the project. Lines are prefixed with their "
            "line numbers so you can cite them."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "File path relative to the project root, e.g. 'src/index.js'.",
                }
            },
            "required": ["path"],
        },
    },
    {
        "name": "search_files",
        "description": (
            "Search text files under a directory for a case-insensitive string. "
            "Returns matching lines as 'path:line: excerpt'. Skips node_modules, .git, "
            "and binary files."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Text to look for."},
                "path": {
                    "type": "string",
                    "description": "Directory to search, relative to the project root. Use '.' for everything.",
                },
            },
            "required": ["query", "path"],
        },
    },
]

_SCHEMAS_BY_NAME = {s["name"]: s["input_schema"] for s in TOOL_SCHEMAS}


class ValidationError(Exception):
    """The model's tool request does not match the schema."""


def validate_tool_call(name: str, arguments: Any) -> dict[str, str]:
    """Return the validated arguments, or raise ValidationError explaining the problem."""
    schema = _SCHEMAS_BY_NAME.get(name)
    if schema is None:
        raise ValidationError(
            f"Unknown tool '{name}'. Available tools: {', '.join(_SCHEMAS_BY_NAME)}."
        )
    if not isinstance(arguments, dict):
        raise ValidationError("Tool arguments must be a JSON object.")

    allowed = schema["properties"].keys()
    unknown = sorted(set(arguments) - set(allowed))
    if unknown:
        raise ValidationError(f"Unknown argument(s) for {name}: {', '.join(unknown)}.")

    validated: dict[str, str] = {}
    for key in schema["required"]:
        if key not in arguments:
            raise ValidationError(f"Missing required argument '{key}' for {name}.")
        value = arguments[key]
        if not isinstance(value, str):
            raise ValidationError(f"Argument '{key}' must be a string.")
        if not value.strip():
            raise ValidationError(f"Argument '{key}' must not be empty.")
        if len(value) > MAX_ARG_CHARS:
            raise ValidationError(f"Argument '{key}' is longer than {MAX_ARG_CHARS} characters.")
        validated[key] = value
    return validated
