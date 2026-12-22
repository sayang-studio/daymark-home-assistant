"""A small client for the parts of Daymark's JSON API the integration reads."""

from __future__ import annotations

import ipaddress
import socket
from typing import Any

from aiohttp import ClientError, ClientResponse, ClientSession, ClientTimeout
from yarl import URL

from .const import REQUEST_TIMEOUT


class DaymarkError(Exception):
    """The server can't be reached, or didn't answer like a Daymark."""


class DaymarkAuthError(DaymarkError):
    """The token is wrong, revoked or has run out."""


class DaymarkUnreachableError(DaymarkError):
    """The request got no answer, or the server failed: worth asking again soon."""


class DaymarkMissingError(DaymarkError):
    """The deck is gone, or isn't the token's any more."""


class InvalidAddressError(ValueError):
    """The text isn't an address of a server."""


class InsecureAddressError(ValueError):
    """Plain http to a server outside the local network would show the token to others."""


def _is_local(host: str) -> bool:
    """Whether a host can only be on the local network."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        try:
            # Systems also read 134744072 and 0x8080808 as addresses, so they are judged as such.
            address = ipaddress.ip_address(socket.inet_aton(host))
        except OSError, ValueError:
            return host == "localhost" or host.endswith(".local") or "." not in host
    return address.is_private or address.is_loopback or address.is_link_local


def server_origin(typed: str) -> str:
    """Tidy a typed address to its origin: https unless it is a local address."""
    text = typed.strip()
    if not text:
        raise InvalidAddressError
    bare = "://" not in text
    try:
        url = URL(f"https://{text}" if bare else text)
        host = url.host
        # The port is read here, inside the try, because yarl checks it late.
        port = url.explicit_port
    except ValueError as err:
        raise InvalidAddressError from err
    if not host or any(c.isspace() for c in host) or url.scheme not in ("http", "https"):
        raise InvalidAddressError
    local = _is_local(host)
    scheme = "http" if bare and local else url.scheme
    if scheme == "http" and not local:
        raise InsecureAddressError
    return str(URL.build(scheme=scheme, host=host, port=port).origin())


class DaymarkClient:
    """Reads one server with one token, and sends the token nowhere else."""

    def __init__(self, session: ClientSession, origin: str, token: str) -> None:
        """Keep what every request needs."""
        self._session = session
        self._token = token
        self.origin = origin

    async def _get(self, path: str, params: dict[str, str] | None, *, auth: bool) -> ClientResponse:
        headers = {"Authorization": f"Bearer {self._token}"} if auth else {}
        # A redirect could carry the token to another address, so none is followed.
        response = await self._session.get(
            f"{self.origin}{path}",
            params=params,
            headers=headers,
            allow_redirects=False,
            timeout=ClientTimeout(total=REQUEST_TIMEOUT.total_seconds()),
        )
        if response.status == 200:
            return response
        response.release()
        if response.status == 401:
            raise DaymarkAuthError("The server doesn't accept the token")
        if response.status == 404:
            raise DaymarkMissingError("Not found")
        if response.status >= 500:
            raise DaymarkUnreachableError(f"The server answered {response.status}")
        raise DaymarkError(f"The server answered {response.status}")

    async def _json(
        self, path: str, params: dict[str, str] | None = None, *, auth: bool = True
    ) -> Any:
        try:
            async with await self._get(path, params, auth=auth) as response:
                return await response.json()
        except (ClientError, TimeoutError) as err:
            raise DaymarkUnreachableError(f"Can't read {path}: {type(err).__name__}") from err
        except ValueError as err:
            raise DaymarkError(f"Can't read {path}: {type(err).__name__}") from err

    async def check_server(self) -> None:
        """Fail unless the address is a Daymark that works; sends no token."""
        health = await self._json("/api/health", auth=False)
        if not isinstance(health, dict) or not {"status", "database", "storage"} <= health.keys():
            raise DaymarkError("Not a Daymark server")

    async def decks(self) -> list[dict[str, Any]]:
        """The decks the token's person is a member of, with their moments."""
        decks = await self._json("/api/decks")
        if not isinstance(decks, list):
            raise DaymarkError("The decks aren't a list")
        return decks

    async def next(self, deck_id: str) -> dict[str, Any] | None:
        """A deck's next moment, or None when nothing is still to come."""
        answer = await self._json("/api/v1/next", {"deck": deck_id})
        if not isinstance(answer, dict) or "next" not in answer:
            raise DaymarkError("The next moment is missing from the answer")
        return answer["next"]

    async def next_picture(self, deck_id: str, width: int, height: int) -> bytes:
        """The picture of a deck's next moment, as a PNG."""
        params = {"deck": deck_id, "width": str(width), "height": str(height)}
        try:
            async with await self._get("/api/v1/next.png", params, auth=True) as response:
                return await response.read()
        except (ClientError, TimeoutError) as err:
            raise DaymarkError(f"Can't read the picture: {type(err).__name__}") from err
