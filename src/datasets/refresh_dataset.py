import time
from typing import Optional

import requests
from loguru import logger

from src.auth import PowerBIAuth

BASE_URL = "https://api.powerbi.com/v1.0/myorg"


def refresh_dataset(
    workspace_id: str,
    dataset_id: str,
    auth: Optional[PowerBIAuth] = None,
    timeout_minutes: int = 60,
    max_retries: int = 3,
) -> dict:
    """
    Trigger a Power BI dataset refresh and poll until completion.

    Returns a dict with keys: status, duration_seconds, request_id.
    Raises RuntimeError on timeout or unrecoverable API errors.
    """
    auth = auth or PowerBIAuth()
    url = f"{BASE_URL}/groups/{workspace_id}/datasets/{dataset_id}/refreshes"

    logger.info(f"Triggering refresh for dataset {dataset_id} in workspace {workspace_id}.")
    _post_refresh_request(url, auth, max_retries)

    start_time = time.time()
    timeout_seconds = timeout_minutes * 60

    logger.info("Polling for refresh completion...")
    while True:
        elapsed = time.time() - start_time
        if elapsed > timeout_seconds:
            raise RuntimeError(
                f"Dataset refresh timed out after {timeout_minutes} minutes. "
                f"Dataset: {dataset_id}, Workspace: {workspace_id}."
            )

        history_url = f"{url}?$top=1"
        resp = requests.get(history_url, headers=auth.get_headers(), timeout=30)
        resp.raise_for_status()
        refreshes = resp.json().get("value", [])

        if not refreshes:
            time.sleep(10)
            continue

        latest = refreshes[0]
        status = latest.get("status", "Unknown")

        if status == "Completed":
            duration = int(time.time() - start_time)
            logger.success(f"Dataset refresh completed in {duration}s. Dataset: {dataset_id}.")
            return {
                "status": "Completed",
                "duration_seconds": duration,
                "request_id": latest.get("requestId"),
                "end_time": latest.get("endTime"),
            }

        if status == "Failed":
            service_exception = latest.get("serviceExceptionJson", "{}")
            raise RuntimeError(
                f"Dataset refresh failed for dataset {dataset_id}.\n"
                f"Power BI error: {service_exception}"
            )

        logger.debug(f"Refresh status: {status}. Elapsed: {elapsed:.0f}s. Waiting 15s...")
        time.sleep(15)


def _post_refresh_request(url: str, auth: PowerBIAuth, max_retries: int) -> None:
    """POST a refresh request with exponential back-off for 429 rate limiting."""
    body = {"notifyOption": "NoNotification"}
    for attempt in range(1, max_retries + 1):
        resp = requests.post(url, headers=auth.get_headers(), json=body, timeout=30)

        if resp.status_code == 202:
            return

        if resp.status_code == 429:
            retry_after = int(resp.headers.get("Retry-After", 60))
            logger.warning(
                f"Rate limited (429). Retry {attempt}/{max_retries}. "
                f"Waiting {retry_after}s."
            )
            time.sleep(retry_after)
            continue

        resp.raise_for_status()

    raise RuntimeError(
        f"Failed to trigger dataset refresh after {max_retries} attempts due to rate limiting."
    )
