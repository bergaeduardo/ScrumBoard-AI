import pathlib

ROOT = pathlib.Path(__file__).parent.parent.parent
README = ROOT / "README.md"
GITATTRIBUTES = ROOT / ".gitattributes"


def test_gitattributes_forces_lf_for_scripts():
    assert GITATTRIBUTES.exists(), ".gitattributes no existe en la raíz del repo"
    content = GITATTRIBUTES.read_text()
    for pattern in ("*.sh", "*.py", "*.sql"):
        line = next((row for row in content.splitlines() if row.strip().startswith(pattern)), None)
        assert line is not None, f".gitattributes debe forzar LF para {pattern}"
        assert "eol=lf" in line, f"la regla para {pattern} debe incluir eol=lf: {line!r}"


def test_readme_documents_admin_bootstrap():
    content = README.read_text()
    assert "api/scripts/create_admin.py" in content, (
        "README debe documentar api/scripts/create_admin.py como paso de bootstrap del primer admin"
    )
    agents_section = content.split("## Connecting an AI Agent via API Token", 1)[1]
    curl_block = agents_section.split("```bash", 2)[2].split("```", 1)[0]
    assert "Authorization: Bearer" in curl_block, (
        "el ejemplo de POST /agents en el README debe incluir el header Authorization"
    )
    assert "max_budget_usd" in curl_block, (
        "el ejemplo de POST /agents en el README debe incluir max_budget_usd"
    )


def test_readme_migration_instructions_correct():
    content = README.read_text()
    assert "frontend/drizzle/0001_better_auth_jwks.sql" not in content, (
        "README no debe referenciar frontend/drizzle/0001_better_auth_jwks.sql (migración incompleta)"
    )
    assert "scripts/migrate-better-auth.sql" in content, (
        "README debe documentar scripts/migrate-better-auth.sql como el camino real de migración"
    )
