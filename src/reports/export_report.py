import time
from pathlib import Path
from typing import Optional

import requests
from loguru import logger

from src.auth import PowerBIAuth

BASE_URL = "https://api.powerbi.com/v1.0/myorg"
POLL_INTERVAL = 5  # seconds between status checks


def export_report_to_pdf(
    workspace_id: str,
    report_id: str,
    output_path: str,
    auth: Optional[PowerBIAuth] = None,
) -> str:
    """Export a Power BI report to PDF and save locally. Returns the output file path."""
    return _export_report(workspace_id, report_id, output_path, "PDF", auth)


def export_report_to_pptx(
    workspace_id: str,
    report_id: str,
    output_path: str,
    auth: Optional[PowerBIAuth] = None,
) -> str:
    """Export a Power BI report to PowerPoint and save locally. Returns the output file path."""
    return _export_report(workspace_id, report_id, output_path, "PPTX", auth)


def _export_report(
    workspace_id: str,
    report_id: str,
    output_path: str,
    format_type: str,
    auth: Optional[PowerBIAuth],
) -> str:
    auth = auth or PowerBIAuth()
    url = f"{BASE_URL}/groups/{workspace_id}/reports/{report_id}/ExportTo"
    body = {"format": format_type}

    logger.info(f"Requesting {format_type} export for report {report_id}.")
    resp = requests.post(url, headers=auth.get_headers(), json=body, timeout=30)
    resp.raise_for_status()

    export_id = resp.json()["id"]
    logger.info(f"Export job started. Export ID: {export_id}. Polling for completion...")

    file_content = _poll_export(workspace_id, report_id, export_id, auth)

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(file_content)

    logger.success(f"Report exported to: {output}")
    return str(output)


def _poll_export(
    workspace_id: str,
    report_id: str,
    export_id: str,
    auth: PowerBIAuth,
    timeout_seconds: int = 300,
) -> bytes:
    status_url = (
        f"{BASE_URL}/groups/{workspace_id}/reports/{report_id}/exports/{export_id}"
    )
    file_url = f"{status_url}/file"
    start = time.time()

    while True:
        if time.time() - start > timeout_seconds:
            raise TimeoutError(
                f"Export timed out after {timeout_seconds}s. Export ID: {export_id}."
            )

        resp = requests.get(status_url, headers=auth.get_headers(), timeout=30)
        resp.raise_for_status()
        data = resp.json()
        status = data.get("status")

        if status == "Succeeded":
            logger.info("Export succeeded. Downloading file...")
            file_resp = requests.get(file_url, headers=auth.get_headers(), timeout=60)
            file_resp.raise_for_status()
            return file_resp.content

        if status == "Failed":
            raise RuntimeError(
                f"Export job failed. Export ID: {export_id}. Response: {data}"
            )

        percent = data.get("percentComplete", 0)
        logger.debug(f"Export status: {status} ({percent}%). Waiting {POLL_INTERVAL}s...")
        time.sleep(POLL_INTERVAL)
