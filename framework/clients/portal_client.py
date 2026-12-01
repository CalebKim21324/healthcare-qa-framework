"""API client for the MedPortal mock app."""
import requests

from framework.config import settings


class PortalClient:
    def __init__(self, base_url: str = settings.portal_url, timeout: float = settings.request_timeout):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()

    def login(self, username: str, password: str) -> requests.Response:
        resp = self.session.post(
            f"{self.base_url}/api/token", json={"username": username, "password": password}, timeout=self.timeout
        )
        if resp.ok:
            self.session.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
        return resp

    def list_patients(self) -> requests.Response:
        return self.session.get(f"{self.base_url}/api/patients", timeout=self.timeout)

    def get_patient(self, patient_id: int) -> requests.Response:
        return self.session.get(f"{self.base_url}/api/patients/{patient_id}", timeout=self.timeout)

    def create_patient(self, payload: dict) -> requests.Response:
        return self.session.post(f"{self.base_url}/api/patients", json=payload, timeout=self.timeout)

    def ask_assistant(self, question: str) -> requests.Response:
        return self.session.post(f"{self.base_url}/api/assistant", json={"question": question}, timeout=self.timeout)
