# 6. Operations after go-live

> Source-derived reference guidance. Not independently validated for a live environment; approve environment-specific changes before applying. [Full sanitized source](source/Azure_Databricks_Workspace_Source_Transcript.md).

- Quarterly access review using `system.access` tables (principals, group membership, entitlements, grant history).
- Key rotation runbook and break-glass procedure tested.
- Capacity review: peak concurrent nodes vs subnet capacity (`system.compute.node_timeline`).
- Cost review by BU tags (`system.billing.usage`).
- Runtime and policy updates through IaC only; no manual changes in prd.
