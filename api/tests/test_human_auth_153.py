"""
SCRUM-072 s153 — Tests que FALLAN HOY (red phase)

Estos tests documentan requisitos que aún no están implementados:
  - jwt() plugin configurado con issuer/audience explícitos
  - Migración para tabla jwks de Better Auth
  - real_login_flow.spec.ts sin page.route (test gaming)
  - CI con job 'e2e' y trigger en 'master'

No modificar este archivo para que pasen — el fix va en el código de producción.
"""

import pathlib
import re

import pytest
import yaml


ROOT = pathlib.Path(__file__).parent.parent.parent

pytestmark = pytest.mark.no_db


# ---------------------------------------------------------------------------
# Test 1: jwt() plugin debe tener issuer y audience explícitos
# ---------------------------------------------------------------------------

def test_jwt_plugin_has_issuer_audience():
    """auth.ts debe llamar jwt() con issuer y audience explícitos y SIN fallbacks ??.

    Sin estos valores Better Auth emite tokens sin restricción de audiencia,
    lo que permite que tokens de un entorno sean válidos en otro.
    Los env vars deben ser estrictamente requeridos: no puede haber valores
    por defecto mediante '??' que enmascaren una configuración incorrecta en
    producción.
    """
    auth_ts = (ROOT / "frontend/src/lib/auth.ts").read_text()

    # El plugin jwt() debe llamarse con issuer y audience explícitos
    assert "issuer" in auth_ts, "jwt() plugin must have explicit issuer"
    assert "audience" in auth_ts, "jwt() plugin must have explicit audience"

    # No puede ser jwt() sin parámetros
    assert not re.search(r'jwt\(\s*\)', auth_ts), (
        "jwt() must have issuer/audience config, not jwt()"
    )

    # Los env vars deben ser REQUERIDOS — sin fallback ?? que oculte errores de config
    assert not re.search(r'issuer\s*:.*\?\?', auth_ts), (
        "issuer must not use ?? fallback — BETTER_AUTH_ISSUER must be strictly required"
    )
    assert not re.search(r'audience\s*:.*\?\?', auth_ts), (
        "audience must not use ?? fallback — BETTER_AUTH_AUDIENCE must be strictly required"
    )


# ---------------------------------------------------------------------------
# Test 2: debe existir migración para la tabla jwks de Better Auth
# ---------------------------------------------------------------------------

def test_better_auth_migration_exists():
    """Debe existir migración para la tabla jwks Y docker-compose.dev.yml debe
    declarar BETTER_AUTH_ISSUER y BETTER_AUTH_AUDIENCE.

    Better Auth necesita la tabla 'jwks' para almacenar las claves de firma.
    Sin esta migración el server arranca pero falla al primer intento de firma.
    Adicionalmente, el entorno de desarrollo debe tener los env vars configurados
    para que los tests locales e2e usen valores reales (no los fallbacks de auth.ts).
    """
    # 1. Debe existir un archivo de migración para la tabla jwks
    candidates = (
        list(ROOT.glob("frontend/drizzle/**/*.sql"))
        + list(ROOT.glob("api/alembic/versions/*.py"))
        + list(ROOT.glob("**/migrations/**/*.sql"))
    )
    jwks_migrations = [
        f for f in candidates
        if "jwks" in f.read_text().lower() or "better_auth" in f.read_text().lower()
    ]
    assert jwks_migrations, (
        f"No migration found for Better Auth jwks table. "
        f"Searched in {len(candidates)} files."
    )

    # 2. docker-compose.dev.yml debe exponer BETTER_AUTH_ISSUER y BETTER_AUTH_AUDIENCE
    # para que el entorno local no use los fallbacks ?? de auth.ts
    dev_compose_path = ROOT / "docker-compose.dev.yml"
    assert dev_compose_path.exists(), "docker-compose.dev.yml not found"
    dev_compose = dev_compose_path.read_text()
    assert "BETTER_AUTH_ISSUER" in dev_compose, (
        "docker-compose.dev.yml must declare BETTER_AUTH_ISSUER "
        "so local dev doesn't silently use the ?? fallback"
    )
    assert "BETTER_AUTH_AUDIENCE" in dev_compose, (
        "docker-compose.dev.yml must declare BETTER_AUTH_AUDIENCE "
        "so local dev doesn't silently use the ?? fallback"
    )


# ---------------------------------------------------------------------------
# Test 3: real_login_flow.spec.ts NO debe usar page.route
# ---------------------------------------------------------------------------

def test_real_login_flow_has_no_page_route():
    """El spec de login real no debe interceptar/mockear requests con page.route.

    Usar page.route en un test llamado 'real_login_flow' invalida el propósito
    del test: si mockea las respuestas del backend no está probando el flujo
    real sino un simulacro — es 'test gaming'.
    """
    spec_path = ROOT / "frontend/tests/e2e/real_login_flow.spec.ts"
    spec = spec_path.read_text()

    assert "page.route" not in spec, (
        "real_login_flow.spec.ts must not use page.route (test gaming)"
    )
    assert "route.fulfill" not in spec, (
        "real_login_flow.spec.ts must not use route.fulfill (test gaming)"
    )


# ---------------------------------------------------------------------------
# Test 4: CI debe tener un job 'e2e'
# ---------------------------------------------------------------------------

def test_ci_has_e2e_job():
    """El workflow de CI debe incluir un job 'e2e' que además ejecute la migración
    drizzle ANTES de correr Playwright, para que la tabla jwks exista en la DB de test.

    El job e2e existe pero actualmente levanta el stack sin correr
    'npx drizzle-kit migrate' o equivalente, por lo que el primer intento de
    sign-in falla con un error de tabla inexistente.
    """
    ci = yaml.safe_load(
        (ROOT / ".github/workflows/ci.yml").read_text()
    )
    assert "e2e" in ci.get("jobs", {}), "CI workflow must have an 'e2e' job"

    # El job e2e debe ejecutar la migración drizzle antes de los tests playwright
    e2e_job = ci.get("jobs", {}).get("e2e", {})
    steps = e2e_job.get("steps", [])
    step_runs = [s.get("run", "") for s in steps if "run" in s]
    all_runs_text = " ".join(step_runs).lower()
    assert "drizzle" in all_runs_text or "migrate" in all_runs_text, (
        "e2e CI job must run 'npx drizzle-kit migrate' (or equivalent) "
        "before playwright so the jwks table exists in the test DB"
    )


# ---------------------------------------------------------------------------
# Test 5: CI trigger push debe incluir 'master'
# ---------------------------------------------------------------------------

def test_ci_trigger_includes_master():
    """El trigger 'push' del workflow CI debe incluir la rama 'master'.

    Si CI solo dispara en 'main' los commits directos a 'master' (si existe
    esa rama como alias o rama de release) no ejecutan la suite.
    """
    ci = yaml.safe_load(
        (ROOT / ".github/workflows/ci.yml").read_text()
    )
    push_branches = ci.get("on", {}).get("push", {}).get("branches", [])
    assert "master" in push_branches, (
        f"CI push trigger must include 'master', got: {push_branches}"
    )
