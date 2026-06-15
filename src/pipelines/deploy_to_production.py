import json
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger

from src.auth import PowerBIAuth
from src.datasets import refresh_dataset
from src.reports import clone_report
from src.workspaces import list_workspace_contents

STATE_FILE = Path("output/deployment_state.json")


def deploy_to_production(
    dev_workspace_id: str,
    prod_workspace_id: str,
    report_ids: list,
    datasource_configs: Optional[list] = None,
    auth: Optional[PowerBIAuth] = None,
) -> dict:
    """
    Full deployment pipeline: dev → production.

    Steps:
      1. Validate dev workspace is accessible and reports exist
      2. Store current prod state for potential rollback
      3. Clone each report from dev to prod
      4. Update datasource credentials (if provided)
      5. Refresh all prod datasets
      6. Validate prod deployment

    Rolls back on any failure. Returns a deployment summary dict.
    """
    auth = auth or PowerBIAuth()
    deployment_id = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    start_time = time.time()

    logger.info(f"=== Deployment {deployment_id} started ===")
    logger.info(f"Source: {dev_workspace_id}  →  Target: {prod_workspace_id}")

    summary = {
        "deployment_id": deployment_id,
        "status": "in_progress",
        "steps": [],
        "cloned_reports": [],
        "refreshed_datasets": [],
        "errors": [],
    }

    try:
        # Step 1: Validate dev workspace
        _step(summary, "validate_dev", lambda: _validate_workspace(dev_workspace_id, report_ids, auth))

        # Step 2: Save prod state for rollback
        _step(summary, "save_prod_state", lambda: _save_prod_state(prod_workspace_id, deployment_id, auth))

        # Step 3: Clone reports
        _step(summary, "clone_reports", lambda: _clone_all(
            dev_workspace_id, prod_workspace_id, report_ids, summary, auth
        ))

        # Step 4: Update datasources
        if datasource_configs:
            from src.datasets import update_datasource_credentials
            _step(summary, "update_datasources", lambda: _update_datasources(
                prod_workspace_id, datasource_configs, auth
            ))

        # Step 5: Refresh prod datasets
        _step(summary, "refresh_datasets", lambda: _refresh_prod_datasets(
            prod_workspace_id, summary, auth
        ))

        # Step 6: Validate prod
        _step(summary, "validate_prod", lambda: _validate_workspace(
            prod_workspace_id, [r["id"] for r in summary["cloned_reports"]], auth
        ))

        summary["status"] = "success"
        summary["duration_seconds"] = int(time.time() - start_time)
        logger.success(
            f"=== Deployment {deployment_id} SUCCEEDED in {summary['duration_seconds']}s ==="
        )

    except Exception as exc:
        summary["status"] = "failed"
        summary["errors"].append(str(exc))
        logger.error(f"Deployment {deployment_id} FAILED: {exc}")
        logger.warning("Initiating rollback...")
        try:
            from src.pipelines.rollback_deployment import rollback_deployment
            rollback_deployment(prod_workspace_id, deployment_id, auth)
        except Exception as rollback_exc:
            logger.error(f"Rollback also failed: {rollback_exc}")
            summary["errors"].append(f"Rollback error: {rollback_exc}")

    return summary


def _step(summary: dict, name: str, fn) -> None:
    logger.info(f"[Step] {name}")
    fn()
    summary["steps"].append(name)
    logger.info(f"[Step] {name} — DONE")


def _validate_workspace(workspace_id: str, report_ids: list, auth: PowerBIAuth) -> None:
    contents = list_workspace_contents(workspace_id, auth)
    existing_ids = {r["id"] for r in contents["reports"]}
    missing = set(report_ids) - existing_ids
    if missing:
        raise ValueError(
            f"Reports not found in workspace {workspace_id}: {missing}"
        )


def _save_prod_state(workspace_id: str, deployment_id: str, auth: PowerBIAuth) -> None:
    contents = list_workspace_contents(workspace_id, auth)
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    history = {}
    if STATE_FILE.exists():
        history = json.loads(STATE_FILE.read_text())
    history[deployment_id] = {
        "workspace_id": workspace_id,
        "timestamp": datetime.utcnow().isoformat(),
        "reports": contents["reports"],
        "datasets": contents["datasets"],
    }
    STATE_FILE.write_text(json.dumps(history, indent=2))
    logger.info(f"Prod state saved to {STATE_FILE}.")


def _clone_all(
    dev_id: str, prod_id: str, report_ids: list, summary: dict, auth: PowerBIAuth
) -> None:
    for report_id in report_ids:
        cloned = clone_report(dev_id, report_id, prod_id, f"prod_{report_id}", auth=auth)
        summary["cloned_reports"].append(cloned)


def _update_datasources(workspace_id: str, datasource_configs: list, auth: PowerBIAuth) -> None:
    from src.datasets import update_datasource_credentials
    for cfg in datasource_configs:
        update_datasource_credentials(workspace_id, cfg["dataset_id"], cfg, auth)


def _refresh_prod_datasets(workspace_id: str, summary: dict, auth: PowerBIAuth) -> None:
    from src.workspaces import list_workspace_contents
    contents = list_workspace_contents(workspace_id, auth)
    for dataset in contents["datasets"]:
        if dataset.get("isRefreshable", False):
            result = refresh_dataset(workspace_id, dataset["id"], auth)
            summary["refreshed_datasets"].append({
                "id": dataset["id"],
                "name": dataset.get("name"),
                **result,
            })
