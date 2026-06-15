from typing import Optional

import requests
from loguru import logger

from src.auth import PowerBIAuth

BASE_URL = "https://api.powerbi.com/v1.0/myorg"


def list_workspaces(auth: Optional[PowerBIAuth] = None) -> list:
    """Return all Power BI workspaces the service principal has access to."""
    auth = auth or PowerBIAuth()
    url = f"{BASE_URL}/groups"

    logger.info("Listing all accessible Power BI workspaces.")
    resp = requests.get(url, headers=auth.get_headers(), timeout=30)
    resp.raise_for_status()

    workspaces = resp.json().get("value", [])
    logger.info(f"Found {len(workspaces)} workspace(s).")
    return workspaces


def list_workspace_contents(
    workspace_id: str,
    auth: Optional[PowerBIAuth] = None,
) -> dict:
    """
    Return all reports and datasets in a workspace.

    Returns dict with keys: workspace_id, reports, datasets.
    """
    auth = auth or PowerBIAuth()
    reports_url = f"{BASE_URL}/groups/{workspace_id}/reports"
    datasets_url = f"{BASE_URL}/groups/{workspace_id}/datasets"

    logger.info(f"Listing contents of workspace {workspace_id}.")

    reports_resp = requests.get(reports_url, headers=auth.get_headers(), timeout=30)
    reports_resp.raise_for_status()
    reports = reports_resp.json().get("value", [])

    datasets_resp = requests.get(datasets_url, headers=auth.get_headers(), timeout=30)
    datasets_resp.raise_for_status()
    datasets = datasets_resp.json().get("value", [])

    logger.info(
        f"Workspace {workspace_id}: {len(reports)} report(s), {len(datasets)} dataset(s)."
    )
    return {
        "workspace_id": workspace_id,
        "reports": reports,
        "datasets": datasets,
    }
