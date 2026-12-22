"""Exercise test database selection without opening any sockets."""

from __future__ import annotations

import pytest

from tests.helpers.isolated_database import check_database_pin, pin_database, postgres_dsn


def test_no_environment_uses_loopback_without_dotenv() -> None:
    env: dict[str, str] = {}
    target = pin_database(env)
    assert target == "postgresql+asyncpg://postgres@127.0.0.1:5432/scaffold_ci"
    assert env["DATABASE_URL"] == env["TEST_DATABASE_URL"] == target
    assert env["PYTHON_DOTENV_DISABLED"] == "1"
    assert env["DATABASE_SSL"] == "false"
    assert pin_database(env) == target


@pytest.mark.parametrize("driver", ["postgresql", "postgresql+asyncpg", "postgresql+psycopg2"])
@pytest.mark.parametrize("host", ["localhost", "127.0.0.1"])
def test_hosted_port_and_escaped_auth_survive_driver_conversion(driver: str, host: str) -> None:
    env = {"DATABASE_URL": f"{driver}://postgres:a%40b@{host}:49213/scaffold_ci"}
    target = pin_database(env)
    assert target == "postgresql+asyncpg://postgres:a%40b@127.0.0.1:49213/scaffold_ci"
    assert postgres_dsn(target) == "postgresql://postgres:a%40b@127.0.0.1:49213/scaffold_ci"
    check_database_pin(env, target, target)


def test_test_url_overrides_ambient_settings_and_libpq_routes() -> None:
    env = {
        "TEST_DATABASE_URL": "postgresql://localhost/scaffold_test",
        "DATABASE_URL": "postgresql://remote.invalid/production",
        "database_url": "postgresql://remote.invalid/other",
        "PGHOSTADDR": "192.0.2.1",
        "PGHOST": "remote.invalid",
        "PGDATABASE": "production",
        "PGSERVICE": "remote",
        "PGSERVICEFILE": "other",
        "PGPORT": "15432",
    }
    target = pin_database(env)
    assert target == "postgresql+asyncpg://127.0.0.1:5432/scaffold_test"
    assert env["DATABASE_URL"] == target
    assert "database_url" not in env
    assert not any(key.startswith("PG") for key in env)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "sqlite://localhost/scaffold_ci",
        "postgresql+other://localhost/scaffold_ci",
        "postgresql://untrusted.invalid/scaffold_ci",
        "postgresql://localhost.invalid/scaffold_ci",
        "postgresql://localhost@remote.invalid/scaffold_ci",
        "postgresql://u@remote.invalid@localhost/scaffold_ci",
        "postgresql://127.0.0.1,remote.invalid/scaffold_ci",
        "postgresql:///scaffold_ci",
        "postgresql://127.0.0.1:0/scaffold_test",
        "postgresql://localhost:65536/scaffold_test",
        "postgresql://localhost/scaffold",
        "postgresql://localhost/scaffold_ci/../other",
        "postgresql://localhost/scaffold_ci%2Fother",
        "postgresql://localhost/scaffold_ci?host=remote.invalid",
        "postgresql://localhost/scaffold_ci?hostaddr=192.0.2.1",
        "postgresql://localhost/scaffold_ci?service=remote",
        "postgresql://localhost/scaffold_ci#ignored",
        "postgresql://localhost/scaffold_ci\n",
    ],
)
def test_invalid_targets_fail_without_falling_back_or_logging_urls(url: str) -> None:
    for env in (
        {"DATABASE_URL": url},
        {"TEST_DATABASE_URL": url, "DATABASE_URL": "postgresql://localhost/scaffold_ci"},
    ):
        before = env.copy()
        with pytest.raises(ValueError, match="loopback") as exc:
            pin_database(env)
        assert "://" not in str(exc.value)
        assert env == before
    with pytest.raises(ValueError, match="loopback"):
        postgres_dsn(url)


def test_ambiguous_migration_target_stops_before_upgrade() -> None:
    env: dict[str, str] = {}
    target = pin_database(env)
    other = "postgresql+asyncpg://remote.invalid/scaffold_ci"
    with pytest.raises(RuntimeError, match="changed"):
        check_database_pin(env, target, other)
    with pytest.raises(RuntimeError, match="changed"):
        check_database_pin({**env, "DATABASE_URL": other}, target, target)
    with pytest.raises(RuntimeError, match="changed"):
        check_database_pin({**env, "PGHOSTADDR": "192.0.2.1"}, target, target)
