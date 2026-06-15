import time
from unittest.mock import MagicMock, patch

import pytest

from src.auth.powerbi_auth import PowerBIAuth


@pytest.fixture
def auth_env(monkeypatch):
    monkeypatch.setenv("CLIENT_ID", "test-client-id")
    monkeypatch.setenv("CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("TENANT_ID", "test-tenant-id")


@pytest.fixture
def mock_msal_app():
    with patch("src.auth.powerbi_auth.msal.ConfidentialClientApplication") as mock_cls:
        mock_app = MagicMock()
        mock_cls.return_value = mock_app
        yield mock_app


class TestPowerBIAuthInit:
    def test_reads_credentials_from_env(self, auth_env, mock_msal_app):
        auth = PowerBIAuth()
        assert auth.client_id == "test-client-id"
        assert auth.tenant_id == "test-tenant-id"

    def test_accepts_explicit_credentials(self, mock_msal_app):
        auth = PowerBIAuth(
            client_id="explicit-id",
            client_secret="explicit-secret",
            tenant_id="explicit-tenant",
        )
        assert auth.client_id == "explicit-id"

    def test_raises_when_client_id_missing(self, monkeypatch, mock_msal_app):
        monkeypatch.delenv("CLIENT_ID", raising=False)
        monkeypatch.setenv("CLIENT_SECRET", "secret")
        monkeypatch.setenv("TENANT_ID", "tenant")
        with pytest.raises((ValueError, KeyError)):
            PowerBIAuth()

    def test_constructs_correct_authority_url(self, auth_env):
        with patch("src.auth.powerbi_auth.msal.ConfidentialClientApplication") as mock_cls:
            mock_cls.return_value = MagicMock()
            PowerBIAuth()
            call_kwargs = mock_cls.call_args[1]
            assert "test-tenant-id" in call_kwargs["authority"]


class TestGetAccessToken:
    def test_returns_token_on_success(self, auth_env, mock_msal_app):
        mock_msal_app.acquire_token_for_client.return_value = {
            "access_token": "test-bearer-token",
            "expires_in": 3600,
        }
        auth = PowerBIAuth()
        token = auth.get_access_token()
        assert token == "test-bearer-token"

    def test_raises_on_auth_failure(self, auth_env, mock_msal_app):
        mock_msal_app.acquire_token_for_client.return_value = {
            "error": "invalid_client",
            "error_description": "Bad credentials",
        }
        auth = PowerBIAuth()
        with pytest.raises(RuntimeError, match="Failed to acquire Power BI access token"):
            auth.get_access_token()

    def test_error_message_contains_error_code(self, auth_env, mock_msal_app):
        mock_msal_app.acquire_token_for_client.return_value = {
            "error": "unauthorized_client",
            "error_description": "The app is not authorized.",
        }
        auth = PowerBIAuth()
        with pytest.raises(RuntimeError) as exc_info:
            auth.get_access_token()
        assert "unauthorized_client" in str(exc_info.value)


class TestTokenCaching:
    def test_reuses_cached_token(self, auth_env, mock_msal_app):
        mock_msal_app.acquire_token_for_client.return_value = {
            "access_token": "cached-token",
            "expires_in": 3600,
        }
        auth = PowerBIAuth()
        auth.get_access_token()
        auth.get_access_token()
        assert mock_msal_app.acquire_token_for_client.call_count == 1

    def test_refreshes_expired_token(self, auth_env, mock_msal_app):
        mock_msal_app.acquire_token_for_client.side_effect = [
            {"access_token": "old-token", "expires_in": 1},
            {"access_token": "new-token", "expires_in": 3600},
        ]
        auth = PowerBIAuth()
        auth.get_access_token()
        # Simulate expiry by back-dating the cache
        auth._cached_token["expires_at"] = time.time() - 10
        second_token = auth.get_access_token()
        assert second_token == "new-token"
        assert mock_msal_app.acquire_token_for_client.call_count == 2

    def test_get_headers_contains_bearer_token(self, auth_env, mock_msal_app):
        mock_msal_app.acquire_token_for_client.return_value = {
            "access_token": "header-test-token",
            "expires_in": 3600,
        }
        auth = PowerBIAuth()
        headers = auth.get_headers()
        assert headers["Authorization"] == "Bearer header-test-token"
        assert headers["Content-Type"] == "application/json"
