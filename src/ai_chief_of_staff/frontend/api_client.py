
from typing import Any
from urllib.parse import quote

import httpx


class APIClientError(Exception):
    """Raised when the FastAPI backend cannot complete a request."""


class APIClient:
    """HTTP client for the AI Chief of Staff FastAPI backend."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            headers={
                "X-Gmail-API-Key": api_key,
                "Accept": "application/json",
            },
        )

    def close(self) -> None:
        self.client.close()

    def _request(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> Any:
        try:
            response = self.client.request(method, path, **kwargs)
            response.raise_for_status()

            if response.status_code == 204:
                return None

            return response.json()

        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code

            try:
                detail = exc.response.json().get(
                    "detail",
                    exc.response.text,
                )
            except ValueError:
                detail = exc.response.text

            raise APIClientError(
                f"Backend returned HTTP {status}: {detail}"
            ) from exc

        except httpx.RequestError as exc:
            raise APIClientError(
                "Could not connect to the FastAPI backend. "
                f"Check that it is running at {self.base_url}."
            ) from exc

    def get_conversations(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            "/conversations",
            params={"limit": limit, "offset": offset},
        )

    def get_conversation(
        self,
        conversation_id: str,
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/conversations/{quote(conversation_id, safe='')}",
        )

    def rename_conversation(
        self,
        conversation_id: str,
        title: str,
    ) -> dict[str, Any]:
        return self._request(
            "PATCH",
            f"/conversations/{quote(conversation_id, safe='')}",
            json={"title": title},
        )

    def delete_conversation(
        self,
        conversation_id: str,
    ) -> None:
        self._request(
            "DELETE",
            f"/conversations/{quote(conversation_id, safe='')}",
        )

    def send_message(
        self,
        message: str,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"message": message}

        if conversation_id:
            payload["conversation_id"] = conversation_id

        return self._request(
            "POST",
            "/assistant/chat",
            json=payload,
        )

    def get_gmail_profile(self) -> dict[str, Any]:
        return self._request("GET", "/gmail/profile")

    def get_inbox(
        self,
        max_results: int = 20,
        query: str = "in:inbox",
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            "/gmail/inbox",
            params={
                "max_results": max_results,
                "query": query,
            },
        )

    def get_gmail_message(
        self,
        message_id: str,
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/gmail/messages/{quote(message_id, safe='')}",
        )

    def get_calendar_events(
        self,
        max_results: int = 50,
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            "/calendar/events",
            params={"max_results": max_results},
        )
