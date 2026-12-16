#!/usr/bin/env python3
"""Validate a ticket YAML file against ticket-schema.json.

Usage: python scripts/validate_yaml.py <path_to_yaml>
Exit 0 on valid, exit 1 on invalid. Errors printed to stderr.
"""
import json
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("pyyaml not installed. Run: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

try:
    import jsonschema
except ImportError:
    print("jsonschema not installed. Run: pip install jsonschema", file=sys.stderr)
    sys.exit(1)

SCHEMA_PATH = Path(__file__).parent.parent / "docs" / "ticket-schema.json"
SHELL_OP_RE = re.compile(r";|&&|\||\$\(")


def load_schema() -> dict:
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


def validate(yaml_path: str) -> list[str]:
    """Return list of error messages; empty list means valid."""
    errors: list[str] = []

    try:
        with open(yaml_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except FileNotFoundError:
        return [f"File not found: {yaml_path}"]
    except yaml.YAMLError as exc:
        return [f"YAML parse error: {exc}"]

    schema = load_schema()
    validator = jsonschema.Draft7Validator(schema)
    for err in validator.iter_errors(data):
        errors.append(f"Schema error at {list(err.absolute_path) or 'root'}: {err.message}")

    if not errors:
        for i, criterion in enumerate(data.get("acceptance_criteria", [])):
            target = criterion.get("target", "")
            match = SHELL_OP_RE.search(target)
            if match:
                errors.append(
                    f"acceptance_criteria[{i}].target contains forbidden shell operator "
                    f"'{match.group()}': {target!r}"
                )

    return errors


def main() -> None:
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <path_to_yaml_or_directory>", file=sys.stderr)
        sys.exit(1)

    target = Path(sys.argv[1])

    if target.is_dir():
        yaml_files = sorted(p for p in target.glob("*.yaml") if p.is_file())
        had_errors = False
        for yaml_file in yaml_files:
            errors = validate(str(yaml_file))
            if errors:
                had_errors = True
                for msg in errors:
                    print(f"{yaml_file}: {msg}", file=sys.stderr)
            else:
                print(f"OK: {yaml_file} is valid")
        if had_errors:
            sys.exit(1)
        sys.exit(0)

    errors = validate(sys.argv[1])
    if errors:
        for msg in errors:
            print(msg, file=sys.stderr)
        sys.exit(1)

    print(f"OK: {sys.argv[1]} is valid")
    sys.exit(0)


if __name__ == "__main__":
    main()
