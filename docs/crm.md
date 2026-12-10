# Future CRM integration (Phase 7)

Status: **interface only, no live connection.** `engine/lcstudio/crm.py` defines `CRMSource`; the only implementation is `NullCRM` (everything stays "Concept demo").

## What a CRM may give the studio
- `capability_confirmed("ai-booking-assistant")`: turns the pilot's label from "Concept demo" to "Workflow demo" (`story.json → capabilityConfirmed`). Sam still approves the change.
- `evidence(since)`: **aggregate, consented, non-identifying** facts as `EvidenceRecord/v1` (e.g. "a booking was saved by the assistant"), `confidential: true` by default.

## What it may never do
- Write to the CRM, send messages, route or score leads.
- Read names, phone numbers, addresses, message content, pricing tables or supplier costs.
- Mix brands: each adapter instance is bound to one `brandId` + `workspaceId`, and `db.Scoped` / `contracts.assert_same_scope` refuse cross-brand data (tests/test_contracts.py).

## Adding an adapter (when Sam asks)
1. A written scope from Sam: which workspace, which facts, who consented.
2. `engine/lcstudio/crm_<vendor>.py` implementing `CRMSource`. Read-only API scopes; credentials from the OS keychain or `.env` (`LCS_CRM_*`), never committed.
3. A test in the style of `test_second_brand_cannot_see_leadcrafters`, using a recorded fixture. No live calls in tests.
4. Licences: Lemo Opuscar's docs licence does not cover use inside a commercial product or service, so CRM/product mode keeps `LEMO_ALLOWED_IN_CRM_MODE = False` until LemoLab grants a commercial licence. Remotion needs a company licence above 3 employees.
