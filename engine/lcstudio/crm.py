"""Future CRM integration boundary (Phase 7). Nothing here talks to a live system.

The studio only ever *reads* from a CRM, through this interface, and only aggregate, consented, non-identifying facts
(e.g. "a booking was saved via the assistant on 2026-12-10"), to turn a "Concept demo" into a verified "Workflow demo"
claim or to feed results into scoring. It never writes to a CRM, never reads contact details, and never routes leads.

To add a real adapter later:
1. implement CRMSource in engine/lcstudio/crm_<vendor>.py, one class per brand/workspace;
2. credentials come from the OS keychain or .env (LCS_CRM_*), never from source; Sam enables it per workspace;
3. return EvidenceRecord/v1 objects (contracts/) with confidential=True unless Sam marks a fact publishable;
4. CRM mode excludes the Lemo Opuscar renderer unless a commercial licence from Lemo is recorded (see docs/integrations.md).
"""
from __future__ import annotations

import datetime as dt
from typing import Protocol

LEMO_ALLOWED_IN_CRM_MODE = False   # Lemo docs licence: commercial use inside a product/service needs a licence


class CRMSource(Protocol):
    brand_id: str
    workspace_id: str

    def capability_confirmed(self, capability: str) -> bool:
        """True only if the capability (e.g. 'ai-booking-assistant') is live for at least one consenting client."""

    def evidence(self, since: dt.date) -> list[dict]:
        """EvidenceRecord/v1 dicts: aggregate, consented, non-identifying. Must not include names, numbers, addresses."""


class NullCRM:
    """Default: no CRM connected. Everything stays 'Concept demo'."""

    def __init__(self, brand_id: str, workspace_id: str):
        self.brand_id, self.workspace_id = brand_id, workspace_id

    def capability_confirmed(self, capability: str) -> bool:
        return False

    def evidence(self, since: dt.date) -> list[dict]:
        return []


def get_source(brand_id: str, workspace_id: str) -> CRMSource:
    return NullCRM(brand_id, workspace_id)
