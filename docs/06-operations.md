# 6. Operations after go-live

> Reference design — validate environment-specific settings before implementation. [Complete workspace build guide](reference/workspace-build-guide.md).

- Quarterly access review using `system.access` tables (principals, group membership, entitlements, grant history).
- Key rotation runbook and break-glass procedure tested.
- Capacity review: peak concurrent nodes vs subnet capacity (`system.compute.node_timeline`).
- Cost review by BU tags (`system.billing.usage`).
- Runtime and policy updates through IaC only; no manual changes in prd.
