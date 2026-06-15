from unittest.mock import MagicMock, call, patch

import pytest
import requests

from src.datasets.refresh_dataset import refresh_dataset, _post_refresh_request
from src.auth.powerbi_auth import PowerBIAuth


@pytest.fixture
def mock_auth():
    auth = MagicMock(spec=PowerBIAuth)
    auth.get_headers.return_value = {"Authorization": "Bearer test-token"}
    return auth


def _make_response(status_code: int, json_data: dict = None, headers: dict = None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    resp.headers = headers or {}
    resp.raise_for_status = MagicMock(
        side_effect=None if status_code < 400 else requests.HTTPError(response=resp)
    )
    return resp


class TestRefreshDataset:
    @patch("src.datasets.refresh_dataset.requests.get")
    @patch("src.datasets.refresh_dataset.requests.post")
    def test_successful_refresh(self, mock_post, mock_get, mock_auth):
        mock_post.return_value = _make_response(202)
        mock_get.return_value = _make_response(200, {
            "value": [{"status": "Completed", "requestId": "req-123", "endTime": "2024-01-01T06:30:00Z"}]
        })

        result = refresh_dataset("ws-1", "ds-1", auth=mock_auth, timeout_minutes=1)

        assert result["status"] == "Completed"
        assert result["request_id"] == "req-123"
        assert "duration_seconds" in result

    @patch("src.datasets.refresh_dataset.time.sleep")
    @patch("src.datasets.refresh_dataset.requests.get")
    @patch("src.datasets.refresh_dataset.requests.post")
    def test_polls_until_completed(self, mock_post, mock_get, mock_sleep, mock_auth):
        mock_post.return_value = _make_response(202)
        mock_get.side_effect = [
            _make_response(200, {"value": [{"status": "Unknown"}]}),
            _make_response(200, {"value": [{"status": "Unknown"}]}),
            _make_response(200, {"value": [{"status": "Completed", "requestId": "r1"}]}),
        ]

        result = refresh_dataset("ws-1", "ds-1", auth=mock_auth)
        assert result["status"] == "Completed"
        assert mock_get.call_count == 3

    @patch("src.datasets.refresh_dataset.requests.get")
    @patch("src.datasets.refresh_dataset.requests.post")
    def test_raises_on_failed_refresh(self, mock_post, mock_get, mock_auth):
        mock_post.return_value = _make_response(202)
        mock_get.return_value = _make_response(200, {
            "value": [{"status": "Failed", "serviceExceptionJson": '{"errorCode":"123"}'}]
        })

        with pytest.raises(RuntimeError, match="Dataset refresh failed"):
            refresh_dataset("ws-1", "ds-1", auth=mock_auth)

    @patch("src.datasets.refresh_dataset.time.time")
    @patch("src.datasets.refresh_dataset.time.sleep")
    @patch("src.datasets.refresh_dataset.requests.get")
    @patch("src.datasets.refresh_dataset.requests.post")
    def test_raises_on_timeout(self, mock_post, mock_get, mock_sleep, mock_time, mock_auth):
        mock_post.return_value = _make_response(202)
        mock_get.return_value = _make_response(200, {"value": [{"status": "Unknown"}]})
        # Simulate timeout: first call returns start time, subsequent calls advance past timeout
        mock_time.side_effect = [0, 0, 3700, 3700, 3700]

        with pytest.raises(RuntimeError, match="timed out"):
            refresh_dataset("ws-1", "ds-1", auth=mock_auth, timeout_minutes=1)


class TestRateLimitRetry:
    @patch("src.datasets.refresh_dataset.time.sleep")
    @patch("src.datasets.refresh_dataset.requests.post")
    def test_retries_on_429(self, mock_post, mock_sleep, mock_auth):
        rate_limited = _make_response(429, headers={"Retry-After": "5"})
        rate_limited.raise_for_status = MagicMock(side_effect=None)
        success = _make_response(202)

        mock_post.side_effect = [rate_limited, rate_limited, success]

        url = "https://api.powerbi.com/v1.0/myorg/groups/ws/datasets/ds/refreshes"
        _post_refresh_request(url, mock_auth, max_retries=3)

        assert mock_post.call_count == 3
        assert mock_sleep.call_count == 2

    @patch("src.datasets.refresh_dataset.time.sleep")
    @patch("src.datasets.refresh_dataset.requests.post")
    def test_raises_after_max_retries(self, mock_post, mock_sleep, mock_auth):
        rate_limited = _make_response(429, headers={"Retry-After": "1"})
        rate_limited.raise_for_status = MagicMock(side_effect=None)
        mock_post.return_value = rate_limited

        url = "https://api.powerbi.com/v1.0/myorg/groups/ws/datasets/ds/refreshes"
        with pytest.raises(RuntimeError, match="rate limiting"):
            _post_refresh_request(url, mock_auth, max_retries=3)
