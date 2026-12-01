"""Thin wrapper around a FHIR R4 REST server. Tests talk to this, never to `requests` directly."""
import requests

from framework.config import settings

FHIR_JSON = "application/fhir+json"


class FhirClient:
    def __init__(self, base_url: str = settings.fhir_base_url, timeout: float = settings.request_timeout):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"Accept": FHIR_JSON, "Content-Type": FHIR_JSON})

    def _url(self, *parts) -> str:
        return "/".join([self.base_url, *map(str, parts)])

    def create(self, resource: dict) -> requests.Response:
        return self.session.post(self._url(resource["resourceType"]), json=resource, timeout=self.timeout)

    def read(self, resource_type: str, resource_id: str) -> requests.Response:
        return self.session.get(self._url(resource_type, resource_id), timeout=self.timeout)

    def update(self, resource: dict) -> requests.Response:
        return self.session.put(
            self._url(resource["resourceType"], resource["id"]), json=resource, timeout=self.timeout
        )

    def delete(self, resource_type: str, resource_id: str) -> requests.Response:
        return self.session.delete(self._url(resource_type, resource_id), timeout=self.timeout)

    def search(self, resource_type: str, **params) -> requests.Response:
        return self.session.get(self._url(resource_type), params=params, timeout=self.timeout)
