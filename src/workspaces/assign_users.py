import csv
from pathlib import Path
from typing import Optional

import requests
from loguru import logger

from src.auth import PowerBIAuth

BASE_URL = "https://api.powerbi.com/v1.0/myorg"

VALID_ROLES = {"Admin", "Member", "Contributor", "Viewer"}


def assign_user_to_workspace(
    workspace_id: str,
    email: str,
    role: str,
    auth: Optional[PowerBIAuth] = None,
) -> None:
    """
    Add or update a user's role in a Power BI workspace.

    role must be one of: Admin, Member, Contributor, Viewer.
    """
    if role not in VALID_ROLES:
        raise ValueError(f"Invalid role '{role}'. Must be one of: {VALID_ROLES}")

    auth = auth or PowerBIAuth()
    url = f"{BASE_URL}/groups/{workspace_id}/users"
    body = {
        "emailAddress": email,
        "groupUserAccessRight": role,
        "principalType": "User",
    }

    logger.info(f"Assigning {email} as {role} in workspace {workspace_id}.")
    resp = requests.post(url, headers=auth.get_headers(), json=body, timeout=30)
    resp.raise_for_status()
    logger.success(f"{email} assigned as {role} in workspace {workspace_id}.")


def bulk_assign_from_csv(
    workspace_id: str,
    csv_path: str,
    auth: Optional[PowerBIAuth] = None,
) -> dict:
    """
    Bulk assign users from a CSV file.

    Expected CSV columns: email, role
    Returns dict with success_count and failures list.
    """
    auth = auth or PowerBIAuth()
    path = Path(csv_path)

    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    successes = 0
    failures = []

    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        required_cols = {"email", "role"}
        if not required_cols.issubset(reader.fieldnames or []):
            raise ValueError(
                f"CSV must contain columns: {required_cols}. "
                f"Found: {reader.fieldnames}"
            )

        for row in reader:
            email = row["email"].strip()
            role = row["role"].strip()
            try:
                assign_user_to_workspace(workspace_id, email, role, auth)
                successes += 1
            except Exception as exc:
                logger.error(f"Failed to assign {email}: {exc}")
                failures.append({"email": email, "role": role, "error": str(exc)})

    logger.info(
        f"Bulk assign complete. Successes: {successes}, Failures: {len(failures)}."
    )
    return {"success_count": successes, "failures": failures}
