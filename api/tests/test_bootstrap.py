from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_env_example_has_required_vars():
    env_file = REPO_ROOT / ".env.example"
    assert env_file.exists(), ".env.example not found"
    content = env_file.read_text()
    for key in ("DB_URL", "REDIS_URL", "SECRET_KEY"):
        assert any(
            line.startswith(key + "=") for line in content.splitlines()
        ), f"Missing key in .env.example: {key}"


def test_monorepo_directory_structure():
    required = ["api", "frontend", "scripts", "backlog", "docs", "mcp-server"]
    for d in required:
        assert (REPO_ROOT / d).is_dir(), f"Missing directory: {d}"
