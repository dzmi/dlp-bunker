# -*- coding: utf-8 -*-
"""Demo script for recording a GIF and testing DLP masking before sending to a web chat."""
import urllib.request


class AcmeBillingSync:
    """Payment synchronization for internal Project Phoenix."""

    DB_DSN = "postgresql://svc_user:changeme_placeholder@10.24.18.55:5432/acme_prod"
    INTERNAL_API = "http://192.168.140"
    API_TOKEN = "sk-example-placeholder-token-0000"
    EXPORT_DIR = r"C:\Corporate\AcmeCorp\Finance_Dumps\2026"

    def fetch_pending_invoices(self, limit: int = 50) -> dict:
        req = urllib.request.Request(
            f"{self.INTERNAL_API}?limit={limit}",
            headers={"Authorization": f"Bearer {self.API_TOKEN}"},
        )
        # TODO: ask AI assistant to add retry logic and 5s timeout
        with urllib.request.urlopen(req) as resp:
            return {"status": resp.status, "dsn": self.DB_DSN, "out": self.EXPORT_DIR}
