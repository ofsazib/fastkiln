"""Clients for other systems: one per system, created once per process.

    class BillingClient(ServiceClient):
        async def get_invoice(self, invoice_id: UUID) -> InvoiceData:
            response = await self.request("GET", f"/api/v1/internal/invoices/{invoice_id}")
            return InvoiceData.model_validate(response.json()["data"])

`fastkiln add client billing` writes the file. Business code never imports httpx: it takes a client.
"""

from shared.clients.http import ServiceClient, UpstreamError, UpstreamTimeoutError, close_clients

__all__ = ["ServiceClient", "UpstreamError", "UpstreamTimeoutError", "close_clients"]
