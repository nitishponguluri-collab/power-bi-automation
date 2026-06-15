# power-bi-automation

Python automation for the **Power BI REST API** — automate dataset refreshes, report exports, workspace management, and production deployments with 90% less manual effort.

---

## Overview

### Problem

Power BI teams operating at scale face the same painful manual work every day:

- Dataset refreshes must be triggered manually or through unreliable scheduled gateways
- Promoting reports from dev to production is a multi-click, error-prone process
- Exporting reports for distribution requires logging into the service for every report
- Auditing workspaces for stale data requires clicking through dozens of screens

### Solution

This repository provides a production-ready Python automation layer on top of the [Power BI REST API](https://learn.microsoft.com/en-us/rest/api/power-bi/), with:

- **Automated dataset refreshes** with parallel execution, retry logic, and failure alerts
- **One-command deployment pipeline** from dev to production with automatic rollback
- **Scheduled PDF/PPTX exports** saved locally with date-stamped filenames
- **Workspace auditing** that surfaces stale datasets as a CSV report
- **GitHub Actions workflows** for daily refresh scheduling and production deployments

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    GitHub Actions                           │
│  ┌─────────────────────┐  ┌──────────────────────────────┐  │
│  │  scheduled_refresh  │  │     deploy_to_prod           │  │
│  │  (cron: 0 6 * * *)  │  │  (push to main + approval)  │  │
│  └──────────┬──────────┘  └──────────────┬───────────────┘  │
└─────────────┼─────────────────────────────┼─────────────────┘
              │                             │
              ▼                             ▼
┌─────────────────────────────────────────────────────────────┐
│                    Python Scripts                           │
│                                                             │
│  bulk_refresh.py        deploy_to_production.py            │
│  scheduled_export.py    rollback_deployment.py             │
│  workspace_audit.py                                         │
└──────────────────────────────┬──────────────────────────────┘
                               │
              ┌────────────────┼────────────────┐
              ▼                ▼                ▼
┌─────────────────┐  ┌─────────────────┐  ┌──────────────────┐
│   src/auth/     │  │  src/datasets/  │  │  src/reports/    │
│  PowerBIAuth    │  │  refresh        │  │  export_report   │
│  (MSAL OAuth2)  │  │  get_history    │  │  clone_report    │
│  token cache    │  │  update_creds   │  │  publish_pbix    │
└────────┬────────┘  └────────┬────────┘  └────────┬─────────┘
         │                    │                     │
         └────────────────────┼─────────────────────┘
                              │
                              ▼
              ┌───────────────────────────────┐
              │     Power BI REST API         │
              │  api.powerbi.com/v1.0/myorg   │
              └───────────────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              ▼                               ▼
    ┌──────────────────┐           ┌──────────────────┐
    │   Dev Workspace  │           │  Prod Workspace  │
    │  (Analytics Dev) │──deploy──▶│ (Analytics Prod) │
    └──────────────────┘           └──────────────────┘
```

---

## Prerequisites

### 1. Azure AD App Registration (Service Principal)

The automation uses client credentials (no user login required). You need one Azure AD app registration:

1. Go to **Azure Portal → Azure Active Directory → App registrations → New registration**
2. Name it `powerbi-automation-sp` (or similar), select **Accounts in this organizational directory only**
3. After creation, note the **Application (client) ID** and **Directory (tenant) ID** from the Overview tab
4. Go to **Certificates & secrets → New client secret** — note the secret value immediately (shown once)
5. Go to **API permissions → Add a permission → Power BI Service** and add:
   - `Dataset.ReadWrite.All`
   - `Report.ReadWrite.All`
   - `Workspace.ReadWrite.All`
   - Click **Grant admin consent**
6. In **Power BI Admin portal → Tenant settings**, enable **"Service principals can use Power BI APIs"** and add your security group or the app directly

### 2. Python

Python 3.9 or higher is required.

---

## Setup

```bash
# 1. Clone the repository
git clone https://github.com/nitishponguluri-collab/power-bi-automation.git
cd power-bi-automation

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate      # Linux/macOS
.venv\Scripts\activate         # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure credentials
cp .env.example .env
# Edit .env and fill in CLIENT_ID, CLIENT_SECRET, TENANT_ID, WORKSPACE_ID

# 5. Configure workspaces and datasets
cp config/config.example.yaml config/config.yaml
# Edit config/config.yaml with your workspace IDs, dataset IDs, and report IDs
```

---

## Usage

### Bulk dataset refresh

Refresh all datasets defined in `config/config.yaml` in parallel:

```bash
python scripts/bulk_refresh.py

# Refresh only the production workspace
python scripts/bulk_refresh.py --workspace production
```

Output:
```
2024-01-15 06:00:01 | INFO | Triggering refresh for dataset ds-001 in workspace ws-prod
2024-01-15 06:00:01 | INFO | Triggering refresh for dataset ds-002 in workspace ws-prod
...
============================================================
BULK REFRESH SUMMARY
  Total datasets : 3
  Succeeded      : 3
  Failed         : 0
  Total time     : 142s
============================================================
```

### Export reports to PDF / PPTX

Export a single report:

```python
from src.auth import PowerBIAuth
from src.reports import export_report_to_pdf

auth = PowerBIAuth()
export_report_to_pdf(
    workspace_id="your-workspace-id",
    report_id="your-report-id",
    output_path="output/reports/sales_2024-01-15.pdf",
    auth=auth,
)
```

Run the daily export scheduler (blocking):

```bash
python scripts/scheduled_export.py

# Run immediately and exit (useful for testing)
python scripts/scheduled_export.py --run-now
```

### Trigger a dataset refresh with polling

```python
from src.auth import PowerBIAuth
from src.datasets import refresh_dataset

auth = PowerBIAuth()
result = refresh_dataset(
    workspace_id="your-workspace-id",
    dataset_id="your-dataset-id",
    auth=auth,
    timeout_minutes=60,
)
print(f"Status: {result['status']}, Duration: {result['duration_seconds']}s")
```

### Deploy reports from dev to production

```python
from src.auth import PowerBIAuth
from src.pipelines import deploy_to_production

auth = PowerBIAuth()
summary = deploy_to_production(
    dev_workspace_id="dev-workspace-id",
    prod_workspace_id="prod-workspace-id",
    report_ids=["report-id-1", "report-id-2"],
    auth=auth,
)
print(summary)
```

### Audit all workspaces

```bash
python scripts/workspace_audit.py

# Flag datasets not refreshed in 14+ days (default is 7)
python scripts/workspace_audit.py --stale-days 14
```

Produces `output/workspace_audit_2024-01-15.csv` with stale dataset flags.

### Assign users to a workspace

```python
from src.workspaces import assign_user_to_workspace, bulk_assign_from_csv

# Single user
assign_user_to_workspace("workspace-id", "user@example.com", "Contributor")

# Bulk from CSV (columns: email, role)
bulk_assign_from_csv("workspace-id", "users.csv")
```

### Get refresh history

```python
from src.datasets import get_refresh_history

history = get_refresh_history("workspace-id", "dataset-id", top=10)
print(f"Failed refreshes: {len(history['failed_refreshes'])}")
print(f"Average duration: {history['average_duration_seconds']:.0f}s")
```

---

## GitHub Actions Setup

### Adding secrets

Go to your repository **Settings → Secrets and variables → Actions → New repository secret** and add:

| Secret name              | Value                                 |
|--------------------------|---------------------------------------|
| `POWERBI_CLIENT_ID`      | Azure AD application client ID        |
| `POWERBI_CLIENT_SECRET`  | Azure AD client secret value          |
| `POWERBI_TENANT_ID`      | Azure AD directory (tenant) ID        |
| `POWERBI_WORKSPACE_ID`   | Default Power BI workspace ID         |
| `SLACK_WEBHOOK_URL`      | Slack incoming webhook (optional)     |
| `SMTP_HOST`              | SMTP server hostname (optional)       |
| `SMTP_USER`              | SMTP username (optional)              |
| `SMTP_PASSWORD`          | SMTP password (optional)              |
| `NOTIFICATION_EMAIL`     | Alert recipient address (optional)    |

### Manual approval for production deployments

The `deploy_to_prod.yml` workflow uses a GitHub **Environment** named `production` to require manual approval before deploying. To configure it:

1. Go to **Settings → Environments → New environment** → name it `production`
2. Enable **Required reviewers** and add yourself or your team
3. Every push to `main` will now pause at the approval gate before deploying

### Scheduling

The scheduled refresh runs daily at **06:00 UTC** via cron. To change the time, edit `.github/workflows/scheduled_refresh.yml`:

```yaml
- cron: "0 6 * * *"    # Change 6 to your desired hour (UTC)
```

---

## API Rate Limits

Power BI enforces the following limits on dataset refreshes:

| Plan                   | Refreshes per day | Concurrent refreshes |
|------------------------|-------------------|----------------------|
| Power BI Pro           | 8 per dataset     | 1 per dataset        |
| Power BI Premium (P1+) | 48 per dataset    | Up to capacity       |

**How retry logic handles rate limits:**

When the API returns HTTP `429 Too Many Requests`, `refresh_dataset.py` reads the `Retry-After` header and sleeps exactly that many seconds before retrying. It retries up to `max_retries` times (default: 3) before raising a `RuntimeError`. This prevents hammering the API while ensuring transient throttling doesn't cause a hard failure.

---

## Security

- **Never commit credentials.** `.env` and `config/config.yaml` are in `.gitignore`. Always use environment variables or GitHub Secrets.
- **Use a dedicated service principal** with the minimum required Power BI API permissions.
- **Rotate client secrets** regularly via Azure AD — update the GitHub secret at the same time.
- **PBIX files are excluded** from git via `.gitignore` as they can contain embedded connection strings.
- The `output/` directory (exported reports) is also excluded — ensure your CI/CD artifact retention policy is appropriate for your data classification.

---

## Running Tests

```bash
pytest tests/ -v

# With coverage
pip install pytest-cov
pytest tests/ -v --cov=src --cov-report=term-missing
```

---

## Project Structure

```
power-bi-automation/
├── src/
│   ├── auth/           # MSAL OAuth2 authentication with token caching
│   ├── datasets/       # Refresh, history, and datasource credential updates
│   ├── reports/        # Export (PDF/PPTX), clone, and publish PBIX
│   ├── workspaces/     # List, create, and manage workspace users
│   └── pipelines/      # Dev→prod deployment and rollback
├── scripts/            # Runnable entry points for automation workflows
├── tests/              # pytest unit tests with mocked API responses
├── config/             # YAML configuration (example provided)
└── .github/workflows/  # GitHub Actions: scheduled refresh + prod deployment
```

---

## June 2026 Compatibility Notes

- **Authentication**: Uses Microsoft Entra ID (formerly Azure AD) service principal authentication via MSAL
- **API**: Power BI REST API v1.0 — all endpoints current as of June 2026
- **Refresh API**: Uses enhanced async refresh endpoint (POST /groups/{groupId}/datasets/{datasetId}/refreshes)
- **Token management**: MSAL handles token caching and refresh automatically — no manual token renewal needed
- **Security**: Store CLIENT_SECRET in Azure Key Vault for production — never in .env files committed to git
- **Alternative library**: Consider `pbipy` (pip install pbipy) as a higher-level wrapper over the raw requests used here

---

## License

MIT
