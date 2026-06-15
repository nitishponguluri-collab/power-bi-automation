import time
from pathlib import Path
from typing import Optional

import requests
from loguru import logger

from src.auth import PowerBIAuth

BASE_URL = "https://api.powerbi.com/v1.0/myorg"
POLL_INTERVAL = 5


def publish_pbix(
    workspace_id: str,
    pbix_file_path: str,
    report_name: str,
    overwrite: bool = True,
    auth: Optional[PowerBIAuth] = None,
) -> dict:
    """
    Publish (import) a .pbix file into a Power BI workspace.

    If a report with the same name already exists and overwrite=True, it is replaced.
    Returns the import metadata dict containing the new report and dataset IDs.
    """
    auth = auth or PowerBIAuth()
    pbix_path = Path(pbix_file_path)

    if not pbix_path.exists():
        raise FileNotFoundError(f"PBIX file not found: {pbix_file_path}")
    if pbix_path.suffix.lower() != ".pbix":
        raise ValueError(f"Expected a .pbix file, got: {pbix_file_path}")

    name_conflict = "CreateOrOverwrite" if overwrite else "Abort"
    url = (
        f"{BASE_URL}/groups/{workspace_id}/imports"
        f"?datasetDisplayName={report_name}&nameConflict={name_conflict}"
    )

    logger.info(f"Publishing '{report_name}' to workspace {workspace_id}. Overwrite: {overwrite}.")

    with pbix_path.open("rb") as f:
        headers = auth.get_headers()
        headers.pop("Content-Type", None)  # multipart/form-data must be set by requests
        resp = requests.post(
            url,
            headers=headers,
            files={"file": (pbix_path.name, f, "application/octet-stream")},
            timeout=120,
        )

    if resp.status_code == 409 and not overwrite:
        raise ValueError(
            f"A report named '{report_name}' already exists in workspace {workspace_id}. "
            f"Set overwrite=True to replace it."
        )

    resp.raise_for_status()
    import_id = resp.json()["id"]
    logger.info(f"Import job started. Import ID: {import_id}. Polling for completion...")

    return _poll_import(import_id, auth)


def _poll_import(import_id: str, auth: PowerBIAuth, timeout_seconds: int = 300) -> dict:
    url = f"{BASE_URL}/imports/{import_id}"
    start = time.time()

    while True:
        if time.time() - start > timeout_seconds:
            raise TimeoutError(f"PBIX import timed out after {timeout_seconds}s.")

        resp = requests.get(url, headers=auth.get_headers(), timeout=30)
        resp.raise_for_status()
        data = resp.json()
        state = data.get("importState")

        if state == "Succeeded":
            reports = data.get("reports", [])
            datasets = data.get("datasets", [])
            logger.success(
                f"PBIX published. Reports: {[r['id'] for r in reports]}, "
                f"Datasets: {[d['id'] for d in datasets]}."
            )
            return data

        if state == "Failed":
            raise RuntimeError(f"PBIX import failed. Import ID: {import_id}. Response: {data}")

        logger.debug(f"Import state: {state}. Waiting {POLL_INTERVAL}s...")
        time.sleep(POLL_INTERVAL)
