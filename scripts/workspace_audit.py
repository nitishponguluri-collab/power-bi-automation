"""
Audit all accessible Power BI workspaces.

Outputs:
  - Console summary
  - output/workspace_audit_<date>.csv with one row per dataset

Flags stale datasets (not refreshed in the last 7 days).

Usage:
    python scripts/workspace_audit.py
    python scripts/workspace_audit.py --stale-days 14
"""

import argparse
import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.auth import PowerBIAuth
from src.datasets import get_refresh_history
from src.workspaces import list_workspaces, list_workspace_contents

STALE_THRESHOLD_DAYS = 7
OUTPUT_DIR = Path("output")


def main():
    parser = argparse.ArgumentParser(description="Audit Power BI workspaces.")
    parser.add_argument("--stale-days", type=int, default=STALE_THRESHOLD_DAYS)
    args = parser.parse_args()

    auth = PowerBIAuth()
    workspaces = list_workspaces(auth)
    logger.info(f"Auditing {len(workspaces)} workspace(s).")

    rows = []
    stale_count = 0

    for ws in workspaces:
        ws_id = ws["id"]
        ws_name = ws.get("name", ws_id)
        logger.info(f"Auditing workspace: {ws_name} ({ws_id})")

        try:
            contents = list_workspace_contents(ws_id, auth)
        except Exception as exc:
            logger.warning(f"Could not read workspace {ws_name}: {exc}")
            continue

        for dataset in contents["datasets"]:
            if not dataset.get("isRefreshable", False):
                continue

            ds_id = dataset["id"]
            ds_name = dataset.get("name", ds_id)
            last_refresh, status, is_stale = _get_last_refresh_info(
                ws_id, ds_id, args.stale_days, auth
            )

            if is_stale:
                stale_count += 1

            rows.append({
                "workspace_id": ws_id,
                "workspace_name": ws_name,
                "dataset_id": ds_id,
                "dataset_name": ds_name,
                "last_refresh_time": last_refresh or "Never",
                "last_refresh_status": status or "Unknown",
                "is_stale": is_stale,
                "report_count": len(contents["reports"]),
            })

    _write_csv(rows)
    _print_summary(rows, stale_count, args.stale_days)


def _get_last_refresh_info(ws_id: str, ds_id: str, stale_days: int, auth: PowerBIAuth):
    try:
        history = get_refresh_history(ws_id, ds_id, top=1, auth=auth)
        refreshes = history.get("refreshes", [])
        if not refreshes:
            return None, None, True

        latest = refreshes[0]
        end_time_str = latest.get("end_time")
        status = latest.get("status")

        if not end_time_str:
            return None, status, True

        end_time = datetime.fromisoformat(end_time_str.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        age_days = (now - end_time).days
        return end_time_str, status, age_days >= stale_days

    except Exception as exc:
        logger.warning(f"Could not get refresh history for dataset {ds_id}: {exc}")
        return None, "Error", True


def _write_csv(rows: list) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    date_stamp = datetime.utcnow().strftime("%Y-%m-%d")
    csv_path = OUTPUT_DIR / f"workspace_audit_{date_stamp}.csv"

    if not rows:
        logger.warning("No refreshable datasets found. CSV not written.")
        return

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    logger.success(f"Audit report saved to: {csv_path}")


def _print_summary(rows: list, stale_count: int, stale_days: int) -> None:
    logger.info("=" * 60)
    logger.info("WORKSPACE AUDIT SUMMARY")
    logger.info(f"  Total workspaces  : {len({r['workspace_id'] for r in rows})}")
    logger.info(f"  Refreshable datasets: {len(rows)}")
    logger.info(f"  Stale (>{stale_days}d)   : {stale_count}")
    if stale_count:
        logger.warning("STALE DATASETS:")
        for r in rows:
            if r["is_stale"]:
                logger.warning(
                    f"  - [{r['workspace_name']}] {r['dataset_name']} "
                    f"(last: {r['last_refresh_time']})"
                )
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
