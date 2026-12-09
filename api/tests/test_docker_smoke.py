"""SCRUM-072: Docker prod compose smoke tests."""


def test_docker_compose_prod_config_valid():
    import pathlib

    import yaml

    root = pathlib.Path(__file__).parent.parent.parent
    compose = yaml.safe_load((root / "docker-compose.prod.yml").read_text())
    api_env = compose["services"]["api"]["environment"]
    env_dict = dict(e.split("=", 1) for e in api_env if "=" in e)
    assert env_dict.get("APP_ENV") == "production"
    assert "JWKS_URL" in env_dict
