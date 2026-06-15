# Microsoft Entra ID (formerly Azure AD) authentication
# Use service principal (client credentials) for all unattended automation
# Never use username/password for production workloads
# Rotate client secrets every 90 days or use certificate-based auth for higher security
# Docs: https://learn.microsoft.com/en-us/power-bi/developer/embedded/embed-service-principal

import os
import time
from typing import Optional

import msal
from dotenv import load_dotenv
from loguru import logger

load_dotenv()

POWER_BI_SCOPE = ["https://analysis.windows.net/powerbi/api/.default"]


class PowerBIAuth:
    """OAuth2 client credentials authentication for the Power BI REST API."""

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        tenant_id: Optional[str] = None,
    ):
        self.client_id = client_id or os.environ["CLIENT_ID"]
        self.client_secret = client_secret or os.environ["CLIENT_SECRET"]
        self.tenant_id = tenant_id or os.environ["TENANT_ID"]

        if not self.client_id:
            raise ValueError("CLIENT_ID is required. Set it in .env or pass as argument.")
        if not self.client_secret:
            raise ValueError("CLIENT_SECRET is required. Set it in .env or pass as argument.")
        if not self.tenant_id:
            raise ValueError("TENANT_ID is required. Set it in .env or pass as argument.")

        authority = f"https://login.microsoftonline.com/{self.tenant_id}"
        self._app = msal.ConfidentialClientApplication(
            client_id=self.client_id,
            client_credential=self.client_secret,
            authority=authority,
        )

        # In-memory token cache: {"token": str, "expires_at": float}
        self._cached_token: dict = {}

    def get_access_token(self) -> str:
        """Return a valid Bearer token, using the cache when possible."""
        now = time.time()
        if self._cached_token and self._cached_token["expires_at"] > now + 30:
            logger.debug("Returning cached Power BI access token.")
            return self._cached_token["token"]

        logger.info("Acquiring new Power BI access token via client credentials flow.")
        result = self._app.acquire_token_for_client(scopes=POWER_BI_SCOPE)

        if "access_token" not in result:
            error = result.get("error", "unknown_error")
            description = result.get("error_description", "No description provided.")
            raise RuntimeError(
                f"Failed to acquire Power BI access token.\n"
                f"Error: {error}\n"
                f"Description: {description}\n"
                f"Verify that CLIENT_ID, CLIENT_SECRET, and TENANT_ID are correct and that "
                f"the service principal has the required Power BI API permissions in Microsoft Entra ID (formerly Azure AD)."
            )

        expires_in = result.get("expires_in", 3600)
        self._cached_token = {
            "token": result["access_token"],
            "expires_at": now + expires_in,
        }
        logger.info(f"Access token acquired. Expires in {expires_in}s.")
        return self._cached_token["token"]

    def get_headers(self) -> dict:
        """Return HTTP headers with a valid Bearer token."""
        return {
            "Authorization": f"Bearer {self.get_access_token()}",
            "Content-Type": "application/json",
        }
