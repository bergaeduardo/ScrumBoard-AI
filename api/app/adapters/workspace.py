"""Workspace adapter: rama, worktree y puerto para un ticket reclamado.

La asignación de branch_name/puerto en el ticket es el contrato que prueba
SCRUM-082 (datos en la fila); crear el worktree real y el puerto físico es
best-effort: en un contenedor sin `.git` (la imagen de la API solo empaqueta
`api/`, no el repo completo) no hay nada que crear, y eso no debe bloquear
`claim`. `scripts/port_assigner.py` se carga por ruta porque vive fuera del
paquete `api/` instalado.
"""
from __future__ import annotations

import importlib.util
import logging
import os
import re
import subprocess
from pathlib import Path
from types import ModuleType

logger = logging.getLogger("scrumboard.workspace")

_REPO_ROOT = Path(__file__).resolve().parents[3]
_PORT_ASSIGNER_PATH = _REPO_ROOT / "scripts" / "port_assigner.py"
_DEFAULT_WORKTREES_ROOT = "/worktrees"


def _worktrees_dir() -> Path:
    """Misma env var y mismo default que ``verification.resolve_worktree``:
    claim crea el worktree donde /verify después lo va a buscar."""
    return Path(os.environ.get("WORKTREES_ROOT") or _DEFAULT_WORKTREES_ROOT)


def _load_port_assigner() -> ModuleType | None:
    if not _PORT_ASSIGNER_PATH.is_file():
        return None
    spec = importlib.util.spec_from_file_location("port_assigner", _PORT_ASSIGNER_PATH)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return (slug[:40].rstrip("-")) or "ticket"


def branch_name_for(ticket_id: str, title: str) -> str:
    return f"feat/{ticket_id}-{slugify(title)}"


def assign_port() -> int | None:
    mod = _load_port_assigner()
    if mod is None:
        logger.warning("port_assigner no disponible; claim no asigna puerto")
        return None
    return mod.assign()


def release_port(port: int | None) -> None:
    if port is None:
        return
    mod = _load_port_assigner()
    if mod is None:
        return
    mod.release(port)


def create_worktree(ticket_id: str, branch_name: str) -> str | None:
    """Best-effort: crea un git worktree real en ``<repo>/wt/<ticket_id>``.

    Devuelve ``None`` (sin lanzar) si no hay repo git disponible o la rama ya
    existe — eso no debe impedir que el ticket pase a in_progress.
    """
    if not (_REPO_ROOT / ".git").exists():
        logger.warning("no hay repo git en %s; claim no crea worktree real", _REPO_ROOT)
        return None
    worktree_path = _worktrees_dir() / ticket_id
    if worktree_path.exists():
        return str(worktree_path)
    try:
        subprocess.run(
            ["git", "worktree", "add", str(worktree_path), "-b", branch_name],
            cwd=str(_REPO_ROOT), capture_output=True, text=True, timeout=30, check=True,
        )
    except Exception as exc:  # subprocess/git errores no deben bloquear claim
        logger.warning("git worktree add falló para %s (no bloqueante): %s", ticket_id, exc)
        return None
    return str(worktree_path)


def cleanup_worktree(ticket_id: str) -> None:
    """Best-effort: remueve el worktree del ticket al completarlo."""
    worktree_path = _worktrees_dir() / ticket_id
    if not worktree_path.exists():
        return
    try:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(worktree_path)],
            cwd=str(_REPO_ROOT), capture_output=True, text=True, timeout=30,
        )
    except Exception as exc:
        logger.warning("git worktree remove falló para %s (no bloqueante): %s", ticket_id, exc)
