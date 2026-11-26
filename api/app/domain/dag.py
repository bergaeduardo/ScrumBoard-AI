from app.domain.state_machine import CyclicDependencyError


def validate_dag(ticket_id: str, depends_on: list[str], all_tickets: dict) -> None:
    """Raise CyclicDependencyError if adding depends_on edges would create a cycle."""
    graph: dict[str, list[str]] = {t: list(all_tickets.get(t, {}).get("depends_on", [])) for t in all_tickets}
    graph[ticket_id] = list(depends_on)

    visited: set[str] = set()
    in_stack: set[str] = set()

    def dfs(node: str) -> None:
        visited.add(node)
        in_stack.add(node)
        for neighbor in graph.get(node, []):
            if neighbor not in visited:
                dfs(neighbor)
            elif neighbor in in_stack:
                raise CyclicDependencyError(f"Cycle detected involving ticket {neighbor}")
        in_stack.discard(node)

    for node in list(graph):
        if node not in visited:
            dfs(node)
