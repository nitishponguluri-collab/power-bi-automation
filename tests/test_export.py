from pathlib import Path
from unittest.mock import MagicMock, patch, call
import tempfile
import os

import pytest

from src.reports.export_report import export_report_to_pdf, export_report_to_pptx, _poll_export
from src.auth.powerbi_auth import PowerBIAuth


@pytest.fixture
def mock_auth():
    auth = MagicMock(spec=PowerBIAuth)
    auth.get_headers.return_value = {"Authorization": "Bearer test-token"}
    return auth


def _make_response(status_code: int, json_data: dict = None, content: bytes = b""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    resp.content = content
    resp.raise_for_status = MagicMock(side_effect=None if status_code < 400 else Exception("HTTP Error"))
    return resp


class TestExportReportToPdf:
    @patch("src.reports.export_report.time.sleep")
    @patch("src.reports.export_report.requests.get")
    @patch("src.reports.export_report.requests.post")
    def test_exports_pdf_successfully(self, mock_post, mock_get, mock_sleep, mock_auth):
        mock_post.return_value = _make_response(202, {"id": "export-id-1"})
        mock_get.side_effect = [
            _make_response(200, {"status": "Running", "percentComplete": 50}),
            _make_response(200, {"status": "Succeeded"}),
            _make_response(200, content=b"%PDF-1.4 fake pdf content"),
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_path = os.path.join(tmp_dir, "report.pdf")
            result_path = export_report_to_pdf("ws-1", "rpt-1", output_path, auth=mock_auth)
            assert result_path == output_path
            assert Path(output_path).exists()
            assert Path(output_path).read_bytes() == b"%PDF-1.4 fake pdf content"

    @patch("src.reports.export_report.time.sleep")
    @patch("src.reports.export_report.requests.get")
    @patch("src.reports.export_report.requests.post")
    def test_exports_pptx_successfully(self, mock_post, mock_get, mock_sleep, mock_auth):
        mock_post.return_value = _make_response(202, {"id": "export-id-2"})
        mock_get.side_effect = [
            _make_response(200, {"status": "Succeeded"}),
            _make_response(200, content=b"fake pptx bytes"),
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_path = os.path.join(tmp_dir, "report.pptx")
            result_path = export_report_to_pptx("ws-1", "rpt-1", output_path, auth=mock_auth)
            assert result_path == output_path
            assert Path(output_path).read_bytes() == b"fake pptx bytes"

    @patch("src.reports.export_report.time.sleep")
    @patch("src.reports.export_report.requests.get")
    @patch("src.reports.export_report.requests.post")
    def test_raises_on_failed_export(self, mock_post, mock_get, mock_sleep, mock_auth):
        mock_post.return_value = _make_response(202, {"id": "export-id-3"})
        mock_get.return_value = _make_response(200, {"status": "Failed"})

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_path = os.path.join(tmp_dir, "report.pdf")
            with pytest.raises(RuntimeError, match="Export job failed"):
                export_report_to_pdf("ws-1", "rpt-1", output_path, auth=mock_auth)

    @patch("src.reports.export_report.time.time")
    @patch("src.reports.export_report.time.sleep")
    @patch("src.reports.export_report.requests.get")
    @patch("src.reports.export_report.requests.post")
    def test_raises_on_timeout(self, mock_post, mock_get, mock_sleep, mock_time, mock_auth):
        mock_post.return_value = _make_response(202, {"id": "export-id-4"})
        mock_get.return_value = _make_response(200, {"status": "Running", "percentComplete": 10})
        mock_time.side_effect = [0, 0, 400, 400, 400]

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_path = os.path.join(tmp_dir, "report.pdf")
            with pytest.raises(TimeoutError, match="Export timed out"):
                export_report_to_pdf("ws-1", "rpt-1", output_path, auth=mock_auth)

    @patch("src.reports.export_report.time.sleep")
    @patch("src.reports.export_report.requests.get")
    @patch("src.reports.export_report.requests.post")
    def test_creates_output_directory_if_missing(self, mock_post, mock_get, mock_sleep, mock_auth):
        mock_post.return_value = _make_response(202, {"id": "export-id-5"})
        mock_get.side_effect = [
            _make_response(200, {"status": "Succeeded"}),
            _make_response(200, content=b"pdf bytes"),
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            nested_path = os.path.join(tmp_dir, "nested", "dir", "report.pdf")
            export_report_to_pdf("ws-1", "rpt-1", nested_path, auth=mock_auth)
            assert Path(nested_path).exists()
