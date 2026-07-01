import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class D1ClientError(RuntimeError):
    """Raised when the Cloudflare D1 REST API returns an error."""


class D1Client:
    def __init__(
        self,
        account_id: str,
        database_id: str,
        api_token: str,
        api_base: str = "https://api.cloudflare.com/client/v4",
        timeout_seconds: float = 20.0,
    ) -> None:
        self._account_id = account_id
        self._database_id = database_id
        self._api_token = api_token
        self._api_base = api_base.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._client = httpx.Client(timeout=timeout_seconds)

    @property
    def query_url(self) -> str:
        return (
            f"{self._api_base}/accounts/{self._account_id}"
            f"/d1/database/{self._database_id}/query"
        )

    def execute(self, sql: str, params: list | None = None) -> dict[str, Any]:
        payload = {"sql": sql, "params": params or []}
        data = self._post(payload)
        result = data.get("result") or []
        statement = result[0] if isinstance(result, list) and result else result
        if not isinstance(statement, dict):
            return {"results": [], "success": True, "meta": {}}
        if statement.get("success", True) is False:
            raise D1ClientError(statement.get("error") or "Cloudflare D1 statement failed.")
        return statement

    def batch(self, statements: list[dict]) -> dict[str, Any]:
        return self._post(statements)

    def _post(self, payload: Any) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._api_token}",
            "Content-Type": "application/json",
        }

        try:
            response = self._client.post(self.query_url, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise D1ClientError(f"Cloudflare D1 request failed: {exc}") from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise D1ClientError(
                f"Cloudflare D1 returned a non-JSON response with status {response.status_code}."
            ) from exc

        if response.status_code >= 400:
            message = self._error_message(data) or response.text
            logger.error("Cloudflare D1 HTTP error status=%s message=%s", response.status_code, message)
            raise D1ClientError(
                f"Cloudflare D1 HTTP {response.status_code}: {message}"
            )

        if not data.get("success", False):
            message = self._error_message(data) or "Cloudflare D1 API request failed."
            logger.error("Cloudflare D1 API error: %s", message)
            raise D1ClientError(message)

        return data

    @staticmethod
    def _error_message(payload: dict[str, Any]) -> str:
        errors = payload.get("errors") or []
        messages = [error.get("message", "unknown error") for error in errors if isinstance(error, dict)]
        return "; ".join(messages)
