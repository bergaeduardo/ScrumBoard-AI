"""Validate that a YAML file is well-formed. Exit 1 on parse error."""
import sys
import yaml


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: validate_yaml.py <file.yaml>", file=sys.stderr)
        sys.exit(1)

    path = sys.argv[1]
    try:
        with open(path) as fh:
            yaml.safe_load(fh)
        print(f"OK: {path}")
    except yaml.YAMLError as exc:
        print(f"INVALID: {path}\n{exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
