"""Unit tests for REST cookie expiry handling."""

import logging
import time
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from typing import Any, cast

import pytest

from pysdk.grvt_raw_base import (
    GrvtApiConfig,
    GrvtCookie,
    GrvtRawSyncBase,
)
from pysdk.grvt_raw_env import GrvtEnv

EXPIRES = "Wed, 09 Jun 2021 10:18:14 GMT"
EXPIRES_EPOCH = 1623233894
LOGIN_PATH = "https://example.invalid/auth/api_key/login"
UTC = timezone.utc  # noqa: UP017 - datetime.UTC needs Python 3.11, the SDK supports 3.10


class FakeResponse:
    """Minimal stand-in for requests.Response."""

    def __init__(self, set_cookie: str) -> None:
        self.ok = True
        self.headers = {
            "Set-Cookie": set_cookie,
            "X-Grvt-Account-Id": "12345",
        }
        self.cookies = {"gravity": "cookie-value"}


class FakeSession:
    """Minimal stand-in for requests.Session that returns one Set-Cookie."""

    def __init__(self, set_cookie: str) -> None:
        self._set_cookie = set_cookie

    def post(self, *args: Any, **kwargs: Any) -> FakeResponse:
        return FakeResponse(self._set_cookie)


def make_client(set_cookie: str) -> GrvtRawSyncBase:
    """Build a sync client whose session returns the given Set-Cookie header."""
    config = GrvtApiConfig(
        env=GrvtEnv.TESTNET,
        trading_account_id=None,
        private_key=None,
        api_key="api-key",
        logger=logging.getLogger("test"),
    )
    client = GrvtRawSyncBase(config)
    cast(Any, client)._session = FakeSession(set_cookie)

    return client


def test_get_cookie_returns_utc_expiry() -> None:
    """A cookie built from a Set-Cookie header must carry a UTC expiry."""
    client = make_client(f"gravity=cookie-value; Expires={EXPIRES}; Path=/")

    cookie = client._get_cookie(LOGIN_PATH, "api-key")

    if cookie is None:
        raise ValueError("expected a cookie")
    if cookie.expires.tzinfo is None:
        raise ValueError("expected a timezone-aware expiry, got a naive datetime")
    if cookie.expires.timestamp() != EXPIRES_EPOCH:
        raise ValueError(f"unexpected epoch: {cookie.expires.timestamp()}")


def test_expired_cookie_is_refreshed() -> None:
    """A cookie whose expiry has passed must be refreshed."""
    client = make_client(f"gravity=v; Expires={EXPIRES}; Path=/")
    client._cookie = GrvtCookie(
        gravity="v",
        expires=datetime.now(UTC) - timedelta(minutes=1),
    )

    if client._should_refresh_cookie() is not True:
        raise ValueError("expected the expired cookie to be refreshed")


def test_fresh_cookie_is_kept() -> None:
    """A cookie that has not expired yet must be reused."""
    client = make_client(f"gravity=v; Expires={EXPIRES}; Path=/")
    client._cookie = GrvtCookie(
        gravity="v",
        expires=datetime.now(UTC) + timedelta(minutes=1),
    )

    if client._should_refresh_cookie() is not False:
        raise ValueError("expected the fresh cookie to be kept")


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="time.tzset is POSIX only")
def test_expired_cookie_is_refreshed_west_of_utc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression: a naive parse made expired cookies look fresh in the Americas."""
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        expired = datetime.now(UTC) - timedelta(minutes=1)
        expires = format_datetime(expired, usegmt=True)
        client = make_client(f"gravity=v; Expires={expires}; Path=/")

        cookie = client._get_cookie(LOGIN_PATH, "api-key")

        if cookie is None:
            raise ValueError("expected a cookie")
        client._cookie = cookie
        if client._should_refresh_cookie() is not True:
            raise ValueError("expected the expired cookie to be refreshed")
    finally:
        monkeypatch.undo()
        time.tzset()
