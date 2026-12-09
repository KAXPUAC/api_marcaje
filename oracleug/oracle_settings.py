import os
from pathlib import Path
from dotenv import load_dotenv
from oracleug.utils.generic import to_int

env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.is_file():
    load_dotenv(dotenv_path=env_path, override=False)


def _env_or_default(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None:
        return default
    stripped = value.strip()
    return stripped or default


class OracleSettings:
    def __init__(self):
        try:
            # oracle credentials
            self.db_name: str = os.getenv("DB_NAME_ORA", "")
            self.db_user: str = os.getenv("DB_USER_ORA", "")
            self.db_pass: str = os.getenv("DB_PASS_ORA", "")
            self.db_host: str = os.getenv("DB_HOST_ORA", "")
            self.db_port: int = to_int(_env_or_default("DB_PORT_ORA", "1521"))
            self.db_dns: str = os.getenv("DB_DNS_ORA", "")
            self.min_conns: int = to_int(_env_or_default("DB_MIN_CONNS_ORA", "2"))
            self.max_conns: int = to_int(_env_or_default("DB_MAX_CONNS_ORA", "10"))
            self.incr_conns: int = to_int(_env_or_default("DB_INCR_CONNS_ORA", "1"))
            self.pool: str = os.getenv("DB_POOL_ORA", "")
            # security
            self.__secret_key: str = os.getenv("SECRET_KEY_UG", "")
            self.__algorithm: str = _env_or_default("ALGORITHM", "HS256")
            self.__access_token_expire_minutes: int = to_int(
                _env_or_default("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
            )
            self.__refresh_token_expire_days: int = to_int(
                _env_or_default("REFRESH_TOKEN_EXPIRE_DAYS", "30")
            )

        except Exception as e:
            raise Exception(f"Error al cargar las configuraciones de Oracle: {e}")

    def get_secret_key(self) -> str:
        return self.__secret_key

    def get_algorithm(self) -> str:
        return self.__algorithm

    def get_access_token_expire_minutes(self) -> int:
        return self.__access_token_expire_minutes

    def get_refresh_token_expire_days(self) -> int:
        return self.__refresh_token_expire_days
