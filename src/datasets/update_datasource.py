from typing import Optional

import requests
from loguru import logger

from src.auth import PowerBIAuth

BASE_URL = "https://api.powerbi.com/v1.0/myorg"

SUPPORTED_DATASOURCE_TYPES = {"Snowflake", "Sql"}


def update_datasource_credentials(
    workspace_id: str,
    dataset_id: str,
    datasource_config: dict,
    auth: Optional[PowerBIAuth] = None,
) -> None:
    """
    Update datasource credentials for a dataset.

    datasource_config for Snowflake:
      {
        "type": "Snowflake",
        "server": "account.snowflakecomputing.com",
        "database": "MY_DB",
        "username": "svc_account",
        "password": "secret"
      }

    datasource_config for SQL Server:
      {
        "type": "Sql",
        "server": "sql-server.database.windows.net",
        "database": "MyDatabase",
        "username": "svc_account",
        "password": "secret"
      }
    """
    _validate_datasource_config(datasource_config)
    auth = auth or PowerBIAuth()

    datasource_type = datasource_config["type"]
    server = datasource_config["server"]
    database = datasource_config["database"]

    logger.info(
        f"Locating {datasource_type} datasource in dataset {dataset_id} "
        f"(server={server}, database={database})."
    )

    datasource_id, gateway_id = _find_datasource(
        workspace_id, dataset_id, datasource_type, server, database, auth
    )

    _patch_credentials(gateway_id, datasource_id, datasource_config, auth)
    logger.success(
        f"Datasource credentials updated. Gateway: {gateway_id}, Datasource: {datasource_id}."
    )


def _validate_datasource_config(config: dict) -> None:
    required_keys = {"type", "server", "database", "username", "password"}
    missing = required_keys - config.keys()
    if missing:
        raise ValueError(f"datasource_config is missing required keys: {missing}")

    if config["type"] not in SUPPORTED_DATASOURCE_TYPES:
        raise ValueError(
            f"Unsupported datasource type '{config['type']}'. "
            f"Supported types: {SUPPORTED_DATASOURCE_TYPES}"
        )


def _find_datasource(
    workspace_id: str,
    dataset_id: str,
    datasource_type: str,
    server: str,
    database: str,
    auth: PowerBIAuth,
) -> tuple:
    url = f"{BASE_URL}/groups/{workspace_id}/datasets/{dataset_id}/datasources"
    resp = requests.get(url, headers=auth.get_headers(), timeout=30)
    resp.raise_for_status()

    for ds in resp.json().get("value", []):
        conn = ds.get("connectionDetails", {})
        if (
            ds.get("datasourceType") == datasource_type
            and conn.get("server") == server
            and conn.get("database") == database
        ):
            return ds["datasourceId"], ds["gatewayId"]

    raise LookupError(
        f"No {datasource_type} datasource found with server='{server}', "
        f"database='{database}' in dataset {dataset_id}."
    )


def _patch_credentials(
    gateway_id: str, datasource_id: str, config: dict, auth: PowerBIAuth
) -> None:
    url = f"{BASE_URL}/gateways/{gateway_id}/datasources/{datasource_id}"
    body = {
        "credentialDetails": {
            "credentialType": "Basic",
            "credentials": (
                f'{{"credentialData":[{{"name":"username","value":"{config["username"]}"}},'
                f'{{"name":"password","value":"{config["password"]}"}}]}}'
            ),
            "encryptedConnection": "Encrypted",
            "encryptionAlgorithm": "None",
            "privacyLevel": "Organizational",
        }
    }
    resp = requests.patch(url, headers=auth.get_headers(), json=body, timeout=30)
    resp.raise_for_status()
