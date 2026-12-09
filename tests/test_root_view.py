import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml
from fastapi.testclient import TestClient

import main
import aws.aws_settings as aws_settings_module
from aws.aws_settings import AWSSettings
from oracleug.ora_db import Oradb
import oracleug.oracle_settings as oracle_settings_module
from oracleug.oracle_settings import OracleSettings

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestOradbCheckHealth(unittest.TestCase):
    def test_oradb_check_health_executes_select_dual_with_timeout(self):
        db = Oradb.__new__(Oradb)
        db.host = "db.galileo.local"
        db.db_port = 1521
        db.service = "ORCL"
        db.db_user = "usr"
        db.db_pass = "pwd"

        fake_cursor = MagicMock()
        fake_cursor.__enter__.return_value = fake_cursor
        fake_cursor.execute.return_value.fetchone.return_value = (1,)

        fake_conn = MagicMock()
        fake_conn.__enter__.return_value = fake_conn
        fake_conn.cursor.return_value = fake_cursor

        with (
            patch("oracleug.ora_db.oracledb.makedsn", return_value="DSN_TEST") as mock_dsn,
            patch("oracleug.ora_db.oracledb.connect", return_value=fake_conn) as mock_connect,
        ):
            self.assertTrue(db.check_health(timeout=2.5))

        mock_dsn.assert_called_once_with("db.galileo.local", 1521, service_name="ORCL")
        mock_connect.assert_called_once_with(
            user="usr",
            password="pwd",
            dsn="DSN_TEST",
            tcp_connect_timeout=2.5,
            retry_count=0,
        )
        self.assertEqual(fake_conn.call_timeout, 2500)
        fake_cursor.execute.assert_called_once_with("SELECT 1 FROM DUAL")


class TestRootViewAndHealth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app)

    def test_root_returns_html_when_healthy(self):
        with (
            patch.object(main.sqlite_store, "check_health", return_value=True),
            patch.object(main, "_check_oracle_health", return_value=True),
        ):
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        html = response.text
        self.assertIn("Universidad Galileo", html)
        self.assertIn(main.app.title, html)
        self.assertIn(f"v{main.app.version}", html)
        self.assertIn(main.APP_ENV_LABEL, html)
        self.assertIn("env-badge", html)
        self.assertIn("/static/logo-busto.png", html)
        self.assertIn('href="/favicon.ico"', html)
        self.assertIn('id="theme-toggle"', html)
        self.assertIn('id="refresh-health"', html)
        self.assertIn("Operativo", html)
        self.assertIn("Base local SQLite", html)
        self.assertIn("Base de datos Oracle", html)
        self.assertEqual(html.count('<span class="pill-text">Conectada</span>'), 2)
        self.assertIn("Reconocimiento Facial", html)
        self.assertIn('href="/docs"', html)
        self.assertIn('href="/redoc"', html)
        self.assertIn('href="/health"', html)

    def test_root_returns_degraded_view_when_sqlite_returns_false(self):
        with (
            patch.object(main.sqlite_store, "check_health", return_value=False),
            patch.object(main, "_check_oracle_health", return_value=True),
        ):
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn('<span class="pill-text">Degradado</span>', response.text)
        self.assertEqual(response.text.count('<span class="pill-text">Error</span>'), 1)
        self.assertEqual(response.text.count('<span class="pill-text">Conectada</span>'), 1)

    def test_root_returns_degraded_view_when_oracle_fails(self):
        with (
            patch.object(main.sqlite_store, "check_health", return_value=True),
            patch.object(main, "Oradb") as mock_oradb_cls,
        ):
            mock_oradb_cls.return_value.check_health.side_effect = RuntimeError("ORA-12170")
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn('<span class="pill-text">Degradado</span>', response.text)
        self.assertEqual(response.text.count('<span class="pill-text">Error</span>'), 1)
        self.assertEqual(response.text.count('<span class="pill-text">Conectada</span>'), 1)

    def test_root_returns_degraded_view_when_sqlite_raises(self):
        with (
            patch.object(
                main.sqlite_store,
                "check_health",
                side_effect=sqlite3.OperationalError("database locked"),
            ),
            patch.object(main, "_check_oracle_health", return_value=True),
        ):
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn('<span class="pill-text">Degradado</span>', response.text)

    def test_root_and_favicon_are_excluded_from_openapi_schema(self):
        response = self.client.get("/openapi.json")
        self.assertEqual(response.status_code, 200)
        schema = response.json()
        self.assertNotIn("/", schema.get("paths", {}))
        self.assertNotIn("/favicon.ico", schema.get("paths", {}))
        self.assertIn("/health", schema.get("paths", {}))

    def test_favicon_and_logo_static_assets_are_served(self):
        fav_resp = self.client.get("/favicon.ico")
        self.assertEqual(fav_resp.status_code, 200)
        self.assertIn("icon", fav_resp.headers["content-type"])
        self.assertGreater(len(fav_resp.content), 0)

        logo_resp = self.client.get("/static/logo-busto.png")
        self.assertEqual(logo_resp.status_code, 200)
        self.assertEqual(logo_resp.headers["content-type"], "image/png")
        self.assertGreater(len(logo_resp.content), 0)

    def test_health_endpoint_contract(self):
        with (
            patch.object(main.sqlite_store, "check_health", return_value=True),
            patch.object(main, "_check_oracle_health", return_value=True),
        ):
            ok_resp = self.client.get("/health")
        self.assertEqual(ok_resp.status_code, 200)
        self.assertEqual(ok_resp.json(), {"status": "ok", "sqlite": "ok", "oracle": "ok"})

        with (
            patch.object(main.sqlite_store, "check_health", return_value=True),
            patch.object(main, "_check_oracle_health", return_value=False),
        ):
            oracle_err_resp = self.client.get("/health")
        self.assertEqual(oracle_err_resp.status_code, 200)
        self.assertEqual(
            oracle_err_resp.json(),
            {"status": "degraded", "sqlite": "ok", "oracle": "error"},
        )

        with (
            patch.object(
                main.sqlite_store,
                "check_health",
                side_effect=sqlite3.OperationalError("io error"),
            ),
            patch.object(main, "_check_oracle_health", return_value=True),
        ):
            sqlite_err_resp = self.client.get("/health")
        self.assertEqual(sqlite_err_resp.status_code, 200)
        self.assertEqual(
            sqlite_err_resp.json(),
            {"status": "degraded", "sqlite": "error", "oracle": "ok"},
        )

    def test_liveness_endpoint_checks_sqlite_only_and_returns_503_on_error(self):
        with (
            patch.object(main.sqlite_store, "check_health", return_value=True),
            patch.object(main, "_check_oracle_health") as mock_oracle,
        ):
            ok_resp = self.client.get("/health/live")
        self.assertEqual(ok_resp.status_code, 200)
        self.assertEqual(ok_resp.json(), {"status": "ok", "sqlite": "ok"})
        mock_oracle.assert_not_called()

        with (
            patch.object(main.sqlite_store, "check_health", return_value=False),
            patch.object(main, "_check_oracle_health") as mock_oracle,
        ):
            fail_resp = self.client.get("/health/live")
        self.assertEqual(fail_resp.status_code, 503)
        self.assertEqual(fail_resp.json(), {"status": "error", "sqlite": "error"})
        mock_oracle.assert_not_called()

        with patch.object(
            main.sqlite_store,
            "check_health",
            side_effect=sqlite3.OperationalError("io error"),
        ):
            exc_resp = self.client.get("/health/live")
        self.assertEqual(exc_resp.status_code, 503)
        self.assertEqual(exc_resp.json(), {"status": "error", "sqlite": "error"})

    def test_production_app_disables_docs_and_hides_doc_links(self):
        prod_app = main.create_app(
            app_env="production",
            app_env_label="Producción",
            enable_docs=False,
        )
        prod_client = TestClient(prod_app)

        self.assertEqual(prod_client.get("/docs").status_code, 404)
        self.assertEqual(prod_client.get("/redoc").status_code, 404)
        self.assertEqual(prod_client.get("/openapi.json").status_code, 404)

        with (
            patch.object(main.sqlite_store, "check_health", return_value=True),
            patch.object(main, "_check_oracle_health", return_value=True),
        ):
            root_resp = prod_client.get("/")

        self.assertEqual(root_resp.status_code, 200)
        self.assertIn("Producción", root_resp.text)
        self.assertIn("env-production", root_resp.text)
        self.assertNotIn('href="/docs"', root_resp.text)
        self.assertNotIn('href="/redoc"', root_resp.text)
        self.assertIn('href="/health"', root_resp.text)


class TestEnvironmentAndDockerConfig(unittest.TestCase):
    def test_oracle_settings_loads_without_dotenv_file_and_with_pool_defaults(self):
        original_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmpdir:
            try:
                os.chdir(tmpdir)
                with patch.dict(
                    os.environ,
                    {
                        "DB_NAME_ORA": "ORCL",
                        "DB_USER_ORA": "usr",
                        "DB_PASS_ORA": "pwd",
                        "DB_HOST_ORA": "ora.local",
                        "DB_PORT_ORA": "   ",
                        "DB_MIN_CONNS_ORA": "",
                        "DB_MAX_CONNS_ORA": "  ",
                        "DB_INCR_CONNS_ORA": "",
                        "ACCESS_TOKEN_EXPIRE_MINUTES": " ",
                        "REFRESH_TOKEN_EXPIRE_DAYS": "",
                        "SECRET_KEY_UG": "test-secret",
                    },
                    clear=False,
                ):
                    settings = OracleSettings()
            finally:
                os.chdir(original_cwd)

        self.assertEqual(settings.db_host, "ora.local")
        self.assertEqual(settings.db_port, 1521)
        self.assertEqual(settings.min_conns, 2)
        self.assertEqual(settings.max_conns, 10)
        self.assertEqual(settings.incr_conns, 1)
        self.assertEqual(settings.get_access_token_expire_minutes(), 60)
        self.assertEqual(settings.get_refresh_token_expire_days(), 30)

    def test_aws_settings_tolerates_empty_or_whitespace_numeric_env_vars(self):
        with patch.dict(
            os.environ,
            {
                "AWS_REGION": " ",
                "COGNITO_IDENTITY_POOL_ID": "us-east-1:00000000-0000-0000-0000-000000000000",
                "FACE_LIVENESS_CONFIDENCE_THRESHOLD": "",
                "FACE_LIVENESS_SESSION_TTL_SECONDS": "   ",
            },
            clear=False,
        ):
            settings = AWSSettings()

        self.assertEqual(settings.region(), "us-east-1")
        self.assertEqual(settings.face_liveness_confidence_threshold(), 90.0)
        self.assertEqual(settings.face_liveness_session_ttl_seconds(), 180)

    def test_resolve_app_env_and_cors_and_bool_parsing(self):
        with patch.dict(os.environ, {"APP_ENV": "beta"}, clear=False):
            self.assertEqual(main._resolve_app_env(), ("beta", "Beta"))
        with patch.dict(os.environ, {"APP_ENV": "production"}, clear=False):
            self.assertEqual(main._resolve_app_env(), ("production", "Producción"))
        with patch.dict(os.environ, {"APP_ENV": "dev"}, clear=False):
            self.assertEqual(main._resolve_app_env(), ("development", "Desarrollo"))

        with patch.dict(
            os.environ,
            {"CORS_ORIGINS": "https://beta.galileo.edu, https://marcaje.galileo.edu "},
            clear=False,
        ):
            self.assertEqual(
                main._resolve_cors_origins(),
                ["https://beta.galileo.edu", "https://marcaje.galileo.edu"],
            )

        self.assertTrue(main._parse_bool("true", False))
        self.assertFalse(main._parse_bool("false", True))
        self.assertTrue(main._parse_bool("", True))
        self.assertFalse(main._parse_bool(None, False))

    def test_docker_and_compose_configuration_invariants(self):
        dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("AS builder", dockerfile)
        self.assertIn("FROM python:3.12-slim-bookworm AS runtime", dockerfile)
        self.assertIn("UV_NO_CACHE=1", dockerfile)
        self.assertIn("UV_PYTHON_DOWNLOADS=0", dockerfile)
        self.assertIn("TZ=America/Guatemala", dockerfile)
        self.assertIn("tzdata", dockerfile)
        self.assertIn("chown -R appuser:appuser /data /backups /app/logs", dockerfile)
        self.assertNotIn("chown -R appuser:appuser /app ", dockerfile)
        self.assertIn("--forwarded-allow-ips", dockerfile)

        dockerignore_lines = {
            line.strip()
            for line in (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        self.assertIn("**/__pycache__", dockerignore_lines)
        self.assertIn("**/*.py[cod]", dockerignore_lines)

        self.assertFalse((REPO_ROOT / "docker-compose.yml").exists())
        beta = yaml.safe_load((REPO_ROOT / "docker-compose.beta.yml").read_text(encoding="utf-8"))
        prod = yaml.safe_load((REPO_ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))

        for compose_cfg in (beta, prod):
            api_svc = compose_cfg["services"]["api"]
            self.assertEqual(api_svc.get("build"), {"context": ".", "dockerfile": "Dockerfile"})
            self.assertEqual(api_svc.get("env_file"), [".env"])
            self.assertEqual(
                api_svc.get("volumes"),
                ["api_sqlite:/data", "api_sqlite_backups:/backups"],
            )
            self.assertEqual(set(compose_cfg.get("volumes", {}).keys()), {"api_sqlite", "api_sqlite_backups"})
            self.assertTrue(api_svc.get("init"))
            self.assertEqual(api_svc.get("restart"), "unless-stopped")
            self.assertIn("ALL", api_svc.get("cap_drop", []))
            self.assertIn("no-new-privileges:true", api_svc.get("security_opt", []))
            self.assertEqual(api_svc["environment"]["SQLITE_DB_PATH"], "/data/api_marcaje.sqlite3")
            self.assertEqual(api_svc["environment"]["SQLITE_BACKUP_DIR"], "/backups")
            self.assertNotIn("ENABLE_DOCS", api_svc["environment"])
            self.assertNotIn("API_WORKERS", api_svc["environment"])
            self.assertNotIn("SQLITE_BACKUP_RETENTION", api_svc["environment"])
            self.assertEqual(api_svc.get("logging", {}).get("driver"), "json-file")
            hc_script = api_svc["healthcheck"]["test"][-1]
            compile(hc_script, "<healthcheck>", "exec")
            self.assertIn("/health/live", hc_script)
            self.assertIn("data.get('status') == 'ok'", hc_script)

        self.assertNotEqual(beta["name"], prod["name"])
        self.assertNotEqual(
            beta["services"]["api"]["container_name"],
            prod["services"]["api"]["container_name"],
        )
        self.assertEqual(beta["services"]["api"]["environment"]["APP_ENV"], "beta")
        self.assertEqual(prod["services"]["api"]["environment"]["APP_ENV"], "production")
        self.assertIn(":-8001}:8000", beta["services"]["api"]["ports"][0])
        self.assertIn(":-8000}:8000", prod["services"]["api"]["ports"][0])

        self.assertEqual(oracle_settings_module.env_path, REPO_ROOT / ".env")
        self.assertEqual(aws_settings_module.env_path, REPO_ROOT / ".env")

        env_example_lines = [
            line.strip()
            for line in (REPO_ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
        ]
        self.assertFalse(any(line.startswith("IMAGE_TAG=") for line in env_example_lines))
        self.assertIn("TZ=America/Guatemala", env_example_lines)


if __name__ == "__main__":
    unittest.main()
