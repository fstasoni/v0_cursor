import os
import time
import requests
from requests.auth import HTTPBasicAuth
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type

from .config import BASE_URL, INDEX


class AuthenticationError(Exception):
    pass


def _build_session(user: str, api_key: str) -> requests.Session:
    session = requests.Session()
    session.auth = HTTPBasicAuth(user, api_key)
    session.headers.update({"Content-Type": "application/json"})
    return session


def get_session() -> requests.Session:
    user = os.environ.get("CVR_API_USER")
    api_key = os.environ.get("CVR_API_KEY")
    if not user or not api_key:
        raise ValueError(
            "Missing CVR_API_USER or CVR_API_KEY environment variables. "
            "Copy .env.example to .env and fill in your credentials from data.virk.dk."
        )
    return _build_session(user, api_key)


class CVRClient:
    def __init__(self, session: requests.Session):
        self.session = session
        self.url = f"{BASE_URL}/{INDEX}/_doc/_search"

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=60),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type((requests.exceptions.ConnectionError,
                                       requests.exceptions.Timeout)),
        reraise=True,
    )
    def search(self, body: dict) -> dict:
        response = self.session.post(self.url, json=body, timeout=(30, 60))

        if response.status_code == 429:
            retry_after = int(response.headers.get("Retry-After", 10))
            time.sleep(retry_after)
            response = self.session.post(self.url, json=body, timeout=(30, 60))

        if response.status_code in (401, 403):
            raise AuthenticationError(
                f"Authentication failed ({response.status_code}). "
                "Check CVR_API_USER and CVR_API_KEY in your .env file."
            )

        if response.status_code == 404:
            raise RuntimeError(
                f"Index not found (404). Check the API endpoint in config.py."
            )

        if response.status_code == 500:
            return {}  # caller will handle empty result

        response.raise_for_status()
        return response.json()
