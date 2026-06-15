from typing import Optional

import requests
from loguru import logger

from src.auth import PowerBIAuth

BASE_URL = "https://api.powerbi.com/v1.0/myorg"


def create_workspace(
    name: str,
    description: str = "",
    auth: Optional[PowerBIAuth] = None,
) -> dict:
    """
    Create a new Power BI workspace (v2 group).

    Returns the created workspace metadata dict including its id.
    """
    auth = auth or PowerBIAuth()
    url = f"{BASE_URL}/groups?workspaceV2=true"
    body = {"name": name}

    logger.info(f"Creating workspace: '{name}'.")
    resp = requests.post(url, headers=auth.get_headers(), json=body, timeout=30)

    if resp.status_code == 409:
        raise ValueError(f"A workspace named '{name}' already exists.")

    resp.raise_for_status()
    workspace = resp.json()
    logger.success(f"Workspace '{name}' created with ID: {workspace.get('id')}.")

    if description:
        _update_description(workspace["id"], description, auth)

    return workspace


def assign_capacity(
    workspace_id: str,
    capacity_id: str,
    auth: Optional[PowerBIAuth] = None,
) -> None:
    """
    Assign a Power BI Premium or Fabric capacity to a workspace.

    capacity_id is the GUID of the capacity visible in the Admin portal.
    """
    auth = auth or PowerBIAuth()
    url = f"{BASE_URL}/groups/{workspace_id}/AssignToCapacity"
    body = {"capacityId": capacity_id}

    logger.info(f"Assigning workspace {workspace_id} to capacity {capacity_id}.")
    resp = requests.post(url, headers=auth.get_headers(), json=body, timeout=30)
    resp.raise_for_status()
    logger.success(f"Workspace {workspace_id} assigned to capacity {capacity_id}.")


def _update_description(workspace_id: str, description: str, auth: PowerBIAuth) -> None:
    url = f"{BASE_URL}/groups/{workspace_id}"
    resp = requests.patch(
        url,
        headers=auth.get_headers(),
        json={"description": description},
        timeout=30,
    )
    resp.raise_for_status()
