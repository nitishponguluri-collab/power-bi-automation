"""
Bulk refresh all datasets defined in config/config.yaml.
Runs refreshes in parallel using ThreadPoolExecutor.

Usage:
    python scripts/bulk_refresh.py
    python scripts/bulk_refresh.py --config config/config.yaml
"""

import argparse
import smtplib
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.mime.text import MIMEText
from pathlib import Path

import yaml
from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.auth import PowerBIAuth
from src.datasets import refresh_dataset


def main():
    parser = argparse.ArgumentParser(description="Bulk refresh Power BI datasets.")
    parser.add_argument("--config", default="config/config.yaml")
    parser.add_argument("--workspace", default=None, help="Filter by workspace name")
    args = parser.parse_args()

    config = _load_config(args.config)
    _configure_logging(config)

    datasets = config.get("datasets", [])
    if args.workspace:
        datasets = [d for d in datasets if d.get("workspace") == args.workspace]

    if not datasets:
        logger.warning("No datasets found to refresh. Check config/config.yaml.")
        return

    workspaces_config = config.get("workspaces", {})
    auth = PowerBIAuth()

    logger.info(f"Starting bulk refresh for {len(datasets)} dataset(s).")
    start_time = time.time()

    results = _parallel_refresh(datasets, workspaces_config, auth, max_workers=4)

    total_time = int(time.time() - start_time)
    _print_summary(results, total_time)

    if config.get("logging", {}).get("notify_on_completion"):
        _send_notification(results, total_time, config)

    failed = [r for r in results if r["status"] == "failed"]
    sys.exit(1 if failed else 0)


def _parallel_refresh(datasets: list, workspaces: dict, auth: PowerBIAuth, max_workers: int) -> list:
    results = []

    def refresh_one(dataset_cfg: dict) -> dict:
        name = dataset_cfg.get("name", dataset_cfg.get("id"))
        workspace_name = dataset_cfg.get("workspace")
        workspace_id = workspaces.get(workspace_name, {}).get("id")

        if not workspace_id:
            return {"name": name, "status": "failed", "error": f"Unknown workspace: {workspace_name}"}

        try:
            result = refresh_dataset(workspace_id, dataset_cfg["id"], auth)
            return {"name": name, "status": "success", **result}
        except Exception as exc:
            logger.error(f"Failed to refresh '{name}': {exc}")
            return {"name": name, "status": "failed", "error": str(exc)}

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(refresh_one, ds): ds for ds in datasets}
        for future in as_completed(futures):
            results.append(future.result())

    return results


def _print_summary(results: list, total_time: int) -> None:
    successes = [r for r in results if r["status"] == "success"]
    failures = [r for r in results if r["status"] == "failed"]

    logger.info("=" * 60)
    logger.info(f"BULK REFRESH SUMMARY")
    logger.info(f"  Total datasets : {len(results)}")
    logger.info(f"  Succeeded      : {len(successes)}")
    logger.info(f"  Failed         : {len(failures)}")
    logger.info(f"  Total time     : {total_time}s")
    if failures:
        logger.error("FAILED DATASETS:")
        for r in failures:
            logger.error(f"  - {r['name']}: {r.get('error')}")
    logger.info("=" * 60)


def _send_notification(results: list, total_time: int, config: dict) -> None:
    import os
    smtp_host = os.getenv("SMTP_HOST")
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    to_addr = os.getenv("NOTIFICATION_EMAIL")

    if not all([smtp_host, smtp_user, smtp_password, to_addr]):
        logger.debug("SMTP not configured — skipping email notification.")
        return

    failures = [r for r in results if r["status"] == "failed"]
    subject = (
        f"Power BI Bulk Refresh: {len(results) - len(failures)}/{len(results)} succeeded"
    )
    body = (
        f"Bulk refresh completed in {total_time}s.\n\n"
        f"Succeeded: {len(results) - len(failures)}\n"
        f"Failed: {len(failures)}\n"
    )
    if failures:
        body += "\nFailed datasets:\n" + "\n".join(f"  - {r['name']}: {r.get('error')}" for r in failures)

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = to_addr

    try:
        with smtplib.SMTP(smtp_host, int(os.getenv("SMTP_PORT", 587))) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
        logger.info(f"Notification sent to {to_addr}.")
    except Exception as exc:
        logger.warning(f"Failed to send email notification: {exc}")


def _load_config(config_path: str) -> dict:
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Config file not found: {config_path}. "
            f"Copy config/config.example.yaml to config/config.yaml and fill in your values."
        )
    with path.open() as f:
        return yaml.safe_load(f)


def _configure_logging(config: dict) -> None:
    log_cfg = config.get("logging", {})
    log_file = log_cfg.get("log_file", "logs/powerbi_automation.log")
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    logger.add(
        log_file,
        level=log_cfg.get("level", "INFO"),
        rotation=log_cfg.get("rotation", "10 MB"),
        retention=log_cfg.get("retention", "30 days"),
    )


if __name__ == "__main__":
    main()
