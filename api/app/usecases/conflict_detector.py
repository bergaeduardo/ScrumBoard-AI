import os


def _prefix_overlaps(path_a: str, path_b: str) -> bool:
    a, b = path_a.rstrip("/"), path_b.rstrip("/")
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def detect_conflicts(new_files: list[str], in_progress_tickets: list) -> list[dict]:
    """Return list of conflict dicts {ticket_id, overlapping_paths} for each blocking ticket."""
    if os.environ.get("SKIP_CONFLICT_CHECK", "").lower() == "true":
        return []

    conflicts = []
    for ticket in in_progress_tickets:
        blocking_files = ticket.files_touched or []
        overlaps = [
            f for f in new_files
            if any(_prefix_overlaps(f, bf) for bf in blocking_files)
        ]
        if overlaps:
            conflicts.append({
                "blocking_ticket_id": ticket.id,
                "overlapping_paths": overlaps,
            })
    return conflicts
