"""Tests for AGENTS.md structure and content."""
import re
from pathlib import Path

AGENTS_MD = Path(__file__).parents[2] / "AGENTS.md"


def _content() -> str:
    return AGENTS_MD.read_text(encoding="utf-8")


def test_all_four_roles_defined():
    text = _content()

    for role in ("@po", "@dev", "@qa", "@sm"):
        assert role in text, f"Role {role} not found in AGENTS.md"

    # Each role section must contain both responsibilities and prohibitions
    role_sections = re.split(r"^#{2,3} @", text, flags=re.MULTILINE)

    found = {"@po": False, "@dev": False, "@qa": False, "@sm": False}
    for section in role_sections:
        for tag in ("po", "dev", "qa", "sm"):
            if section.startswith(tag):
                resp = re.search(r"responsabilidades|responsibilities", section, re.IGNORECASE)
                proh = re.search(r"prohibiciones|prohibitions", section, re.IGNORECASE)
                assert resp, f"@{tag} section missing Responsibilities/Responsabilidades"
                assert proh, f"@{tag} section missing Prohibitions/Prohibiciones"
                found[f"@{tag}"] = True

    for role, was_found in found.items():
        assert was_found, f"Could not locate dedicated section for {role}"


def test_six_rules_present():
    text = _content().lower()

    # Rule 1: review gate — done requires @qa validation
    assert re.search(r"review gate|done.{0,60}qa|criterios.{0,60}done", text), \
        "Rule 1 (review gate) not found"

    # Rule 2: conventional commits with ticket ID
    assert re.search(r"convencional|scrum-\d{3}|feat\(scrum", text), \
        "Rule 2 (conventional commits / trazabilidad) not found"

    # Rule 3: tests delivered before in-review
    assert re.search(r"tests.{0,60}in-review|in-review.{0,60}tests", text), \
        "Rule 3 (tests before in-review) not found"

    # Rule 4: schema changes only via Alembic
    assert re.search(r"alembic|migraci", text), \
        "Rule 4 (Alembic / migraciones) not found"

    # Rule 5: Idempotency-Key + events log
    assert re.search(r"idempotency|idempotent", text), \
        "Rule 5 (Idempotency-Key / events) not found"

    # Rule 6: blocked + escalation to @po
    assert re.search(r"blocked.{0,80}escala|blocked.{0,80}bloquea|escala.{0,80}blocked", text), \
        "Rule 6 (blocked / escalado) not found"
