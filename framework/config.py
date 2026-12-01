"""
Central configuration. Values come from environment variables (optionally loaded from
a .env file) so the same tests can run against local, CI, or staging environments.
"""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    env: str = os.getenv("TEST_ENV", "local")
    fhir_base_url: str = os.getenv("FHIR_BASE_URL", "https://hapi.fhir.org/baseR4")
    portal_host: str = os.getenv("PORTAL_HOST", "127.0.0.1")
    portal_port: int = int(os.getenv("PORTAL_PORT", "8765"))
    admin_user: str = os.getenv("PORTAL_ADMIN_USER", "admin")
    admin_password: str = os.getenv("PORTAL_ADMIN_PASSWORD", "admin-test-pass")
    viewer_user: str = os.getenv("PORTAL_VIEWER_USER", "viewer")
    viewer_password: str = os.getenv("PORTAL_VIEWER_PASSWORD", "viewer-test-pass")
    request_timeout: float = float(os.getenv("REQUEST_TIMEOUT", "20"))

    @property
    def portal_url(self) -> str:
        return f"http://{self.portal_host}:{self.portal_port}"


settings = Settings()
