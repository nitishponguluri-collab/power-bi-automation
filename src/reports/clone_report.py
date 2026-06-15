from typing import Optional

import requests
from loguru import logger

from src.auth import PowerBIAuth

BASE_URL = "https://api.powerbi.com/v1.0/myorg"


def clone_report(
    source_workspace_id: str,
    report_id: str,
    target_workspace_id: str,
    new_name: str,
    target_dataset_id: Optional[str] = None,
    auth: Optional[PowerBIAuth] = None,
) -> dict:
    """
    Clone a report from one workspace to another.

    Useful for promoting dev reports to production.
    If target_dataset_id is provided, the cloned report is rebound to that dataset.

    Returns the new report metadata dict.
    """
    auth = auth or PowerBIAuth()
    url = f"{BASE_URL}/groups/{source_workspace_id}/reports/{report_id}/Clone"

    body: dict = {
        "name": new_name,
        "targetGroupId": target_workspace_id,
    }
    if target_dataset_id:
        body["targetModelId"] = target_dataset_id

    logger.info(
        f"Cloning report {report_id} from workspace {source_workspace_id} "
        f"to {target_workspace_id} as '{new_name}'."
    )
    resp = requests.post(url, headers=auth.get_headers(), json=body, timeout=30)

    if resp.status_code == 409:
        raise ValueError(
            f"A report named '{new_name}' already exists in the target workspace {target_workspace_id}. "
            f"Delete or rename it before cloning."
        )

    resp.raise_for_status()
    cloned = resp.json()
    logger.success(f"Report cloned successfully. New report ID: {cloned.get('id')}.")
    return cloned
