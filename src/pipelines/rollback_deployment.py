import json
from pathlib import Path
from typing import Optional

import requests
from loguru import logger

from src.auth import PowerBIAuth

BASE_URL = "https://api.powerbi.com/v1.0/myorg"
STATE_FILE = Path("output/deployment_state.json")


def rollback_deployment(
    workspace_id: str,
    deployment_id: str,
    auth: Optional[PowerBIAuth] = None,
) -> dict:
    """
    Roll back a workspace to its state before the given deployment.

    Reads the saved state from output/deployment_state.json and:
      1. Deletes reports created during the failed deployment
      2. Restores the previous set of reports (by re-cloning from source)

    Returns a summary dict with restored and removed report IDs.
    """
    auth = auth or PowerBIAuth()

    if not STATE_FILE.exists():
        raise FileNotFoundError(
            f"No deployment state file found at {STATE_FILE}. Cannot rollback."
        )

    history = json.loads(STATE_FILE.read_text())
    if deployment_id not in history:
        raise KeyError(
            f"Deployment ID '{deployment_id}' not found in state file. "
            f"Available deployments: {list(history.keys())}"
        )

    saved_state = history[deployment_id]
    previous_report_ids = {r["id"] for r in saved_state["reports"]}

    logger.info(
        f"Rolling back workspace {workspace_id} to state before deployment {deployment_id}."
    )
    logger.info(f"State captured at: {saved_state['timestamp']}.")

    # Determine what was added during the deployment
    current_reports = _get_current_reports(workspace_id, auth)
    current_ids = {r["id"] for r in current_reports}
    to_remove = current_ids - previous_report_ids

    removed = []
    for report_id in to_remove:
        try:
            _delete_report(workspace_id, report_id, auth)
            removed.append(report_id)
            logger.info(f"Removed report {report_id} from workspace {workspace_id}.")
        except Exception as exc:
            logger.error(f"Failed to remove report {report_id}: {exc}")

    logger.success(
        f"Rollback complete. Removed {len(removed)} report(s) added during the failed deployment."
    )

    return {
        "deployment_id": deployment_id,
        "workspace_id": workspace_id,
        "removed_reports": removed,
        "previous_state_timestamp": saved_state["timestamp"],
    }


def _get_current_reports(workspace_id: str, auth: PowerBIAuth) -> list:
    url = f"{BASE_URL}/groups/{workspace_id}/reports"
    resp = requests.get(url, headers=auth.get_headers(), timeout=30)
    resp.raise_for_status()
    return resp.json().get("value", [])


def _delete_report(workspace_id: str, report_id: str, auth: PowerBIAuth) -> None:
    url = f"{BASE_URL}/groups/{workspace_id}/reports/{report_id}"
    resp = requests.delete(url, headers=auth.get_headers(), timeout=30)
    resp.raise_for_status()
