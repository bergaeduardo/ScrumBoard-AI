import json
import subprocess
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[2]
_MONITORING_COMPOSE = _ROOT / "docker-compose.monitoring.yml"
_BASE_COMPOSE = _ROOT / "docker-compose.yml"
_PROMETHEUS_CFG = _ROOT / "monitoring" / "prometheus.yml"
_DASHBOARD = _ROOT / "monitoring" / "grafana" / "dashboards" / "scrumboard.json"


def test_monitoring_compose_has_prometheus_and_grafana():
    with open(_MONITORING_COMPOSE) as f:
        data = yaml.safe_load(f)
    services = data.get("services", {})
    assert "prometheus" in services, "prometheus service missing"
    assert "grafana" in services, "grafana service missing"

    prom = services["prometheus"]
    grafana = services["grafana"]

    # Prometheus should mount prometheus.yml
    vol_strings = " ".join(str(v) for v in prom.get("volumes", []))
    assert "prometheus.yml" in vol_strings

    # Grafana should mount provisioning directory
    grafana_vols = " ".join(str(v) for v in grafana.get("volumes", []))
    assert "provisioning" in grafana_vols


def test_prometheus_scrape_targets():
    with open(_PROMETHEUS_CFG) as f:
        data = yaml.safe_load(f)

    scrape_configs = data.get("scrape_configs", [])
    all_targets = []
    for job in scrape_configs:
        for sc in job.get("static_configs", []):
            all_targets.extend(sc.get("targets", []))

    targets_str = " ".join(all_targets)
    assert "api:8000" in targets_str, f"api:8000 not found in scrape targets: {targets_str}"
    assert "mcp-server:8001" in targets_str, f"mcp-server:8001 not found in scrape targets: {targets_str}"


def test_grafana_dashboard_panels():
    with open(_DASHBOARD) as f:
        dashboard = json.load(f)

    panels = dashboard.get("panels", [])
    assert len(panels) >= 2, "Dashboard should have at least 2 panels"

    # Collect all metric expressions used in panels
    all_exprs = []
    for panel in panels:
        for target in panel.get("targets", []):
            all_exprs.append(target.get("expr", ""))

    exprs_str = " ".join(all_exprs)
    assert "ticket_transitions_total" in exprs_str, \
        f"ticket_transitions_total not found in dashboard panel expressions: {exprs_str}"
    assert "mcp_tool_calls_total" in exprs_str, \
        f"mcp_tool_calls_total not found in dashboard panel expressions: {exprs_str}"


def test_monitoring_compose_validates():
    result = subprocess.run(
        [
            "docker", "compose",
            "-f", str(_BASE_COMPOSE),
            "-f", str(_MONITORING_COMPOSE),
            "config",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"docker compose config failed:\nstdout: {result.stdout}\nstderr: {result.stderr}"
    )
