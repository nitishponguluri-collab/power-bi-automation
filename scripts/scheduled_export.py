"""
Schedule daily PDF/PPTX exports for reports defined in config/config.yaml.

Usage:
    python scripts/scheduled_export.py              # runs scheduler (blocking)
    python scripts/scheduled_export.py --run-now    # run exports immediately and exit
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

import schedule
import time
import yaml
from loguru import logger

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.auth import PowerBIAuth
from src.reports import export_report_to_pdf, export_report_to_pptx


def export_all(config: dict, auth: PowerBIAuth) -> None:
    date_stamp = datetime.utcnow().strftime("%Y-%m-%d")
    workspaces = config.get("workspaces", {})
    exports = config.get("reports", {}).get("scheduled_exports", [])

    if not exports:
        logger.warning("No scheduled exports configured. Check config/config.yaml.")
        return

    for export_cfg in exports:
        workspace_name = export_cfg.get("workspace")
        workspace_id = workspaces.get(workspace_name, {}).get("id")

        if not workspace_id:
            logger.error(f"Unknown workspace '{workspace_name}'. Skipping.")
            continue

        report_id = export_cfg["report_id"]
        fmt = export_cfg.get("format", "PDF").upper()
        output_dir = Path(export_cfg.get("output_dir", "output/reports"))
        report_name = export_cfg.get("name", report_id)
        ext = "pdf" if fmt == "PDF" else "pptx"
        output_path = output_dir / f"{report_name}_{date_stamp}.{ext}"

        try:
            if fmt == "PDF":
                export_report_to_pdf(workspace_id, report_id, str(output_path), auth)
            elif fmt == "PPTX":
                export_report_to_pptx(workspace_id, report_id, str(output_path), auth)
            else:
                logger.error(f"Unsupported format '{fmt}' for report '{report_name}'. Skipping.")
        except Exception as exc:
            logger.error(f"Export failed for '{report_name}': {exc}")


def main():
    parser = argparse.ArgumentParser(description="Scheduled Power BI report exports.")
    parser.add_argument("--config", default="config/config.yaml")
    parser.add_argument("--run-now", action="store_true", help="Run exports immediately and exit.")
    args = parser.parse_args()

    config = _load_config(args.config)
    _configure_logging(config)
    auth = PowerBIAuth()

    if args.run_now:
        logger.info("Running exports immediately (--run-now).")
        export_all(config, auth)
        return

    export_time = "06:00"
    logger.info(f"Scheduler started. Exports will run daily at {export_time} UTC.")
    schedule.every().day.at(export_time).do(export_all, config=config, auth=auth)

    while True:
        schedule.run_pending()
        time.sleep(60)


def _load_config(config_path: str) -> dict:
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with path.open() as f:
        return yaml.safe_load(f)


def _configure_logging(config: dict) -> None:
    log_cfg = config.get("logging", {})
    log_file = log_cfg.get("log_file", "logs/powerbi_automation.log")
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    logger.add(log_file, level=log_cfg.get("level", "INFO"))


if __name__ == "__main__":
    main()
