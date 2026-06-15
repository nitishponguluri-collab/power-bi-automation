from datetime import datetime
from typing import Optional

import requests
from loguru import logger

from src.auth import PowerBIAuth

BASE_URL = "https://api.powerbi.com/v1.0/myorg"


def get_refresh_history(
    workspace_id: str,
    dataset_id: str,
    top: int = 10,
    auth: Optional[PowerBIAuth] = None,
) -> dict:
    """
    Retrieve recent refresh history for a dataset.

    Returns a dict with:
      - refreshes: list of refresh records
      - failed_refreshes: subset where status == 'Failed'
      - average_duration_seconds: mean duration of completed refreshes
    """
    auth = auth or PowerBIAuth()
    url = f"{BASE_URL}/groups/{workspace_id}/datasets/{dataset_id}/refreshes?$top={top}"

    logger.info(f"Fetching last {top} refreshes for dataset {dataset_id}.")
    resp = requests.get(url, headers=auth.get_headers(), timeout=30)
    resp.raise_for_status()

    raw_refreshes = resp.json().get("value", [])
    refreshes = [_parse_refresh(r) for r in raw_refreshes]

    failed = [r for r in refreshes if r["status"] == "Failed"]
    completed = [r for r in refreshes if r["duration_seconds"] is not None]
    avg_duration = (
        sum(r["duration_seconds"] for r in completed) / len(completed)
        if completed
        else None
    )

    logger.info(
        f"Found {len(refreshes)} refreshes. Failed: {len(failed)}. "
        f"Avg duration: {avg_duration:.0f}s." if avg_duration else
        f"Found {len(refreshes)} refreshes. Failed: {len(failed)}. Avg duration: N/A."
    )

    return {
        "refreshes": refreshes,
        "failed_refreshes": failed,
        "average_duration_seconds": avg_duration,
    }


def _parse_refresh(raw: dict) -> dict:
    start_str = raw.get("startTime")
    end_str = raw.get("endTime")

    start_time = _parse_dt(start_str)
    end_time = _parse_dt(end_str)

    duration = None
    if start_time and end_time:
        duration = int((end_time - start_time).total_seconds())

    return {
        "request_id": raw.get("requestId"),
        "status": raw.get("status", "Unknown"),
        "start_time": start_str,
        "end_time": end_str,
        "duration_seconds": duration,
        "refresh_type": raw.get("refreshType"),
        "service_exception": raw.get("serviceExceptionJson"),
    }


def _parse_dt(dt_str: Optional[str]) -> Optional[datetime]:
    if not dt_str:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(dt_str, fmt)
        except ValueError:
            continue
    return None
