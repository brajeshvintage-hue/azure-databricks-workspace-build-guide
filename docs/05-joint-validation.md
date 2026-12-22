# 5. Validation (joint)

> Source-derived reference guidance. Not independently validated for a live environment; approve environment-specific changes before applying. [Full sanitized source](source/Azure_Databricks_Workspace_Source_Transcript.md).

| Check | Expected result | Owner |
|---|---|---|
| Cluster starts | Nodes have no public IPs; IPs within host/container CIDRs | Platform |
| Workspace DNS | `<workspace>.azuredatabricks.net` resolves to a private IP from on-prem and clusters | Network |
| Public access | Workspace UI unreachable from internet (fully private posture) | Network |
| Storage access | Storage accounts reject public access; cluster resolves storage to private IP | Network / Platform |
| Unity Catalog | Storage credential validation passes; managed table created from classic and serverless compute lands in BU storage | Platform |
| Catalog isolation | Catalog not visible from unbound workspaces | Platform |
| Grants | Analyst can `SELECT` consumption data but cannot create tables in prd; no grants or ownership held by individuals | Platform |
| Identity | New Entra group member gains access; removal revokes it; no Databricks-created groups | Security / Platform |
| CI/CD | Bundle deploy via workload identity federation with no stored secret; jobs run as service principal | Platform |
| Source connectivity | Connection tests to on-prem and SaaS sources succeed from a cluster | Network / Platform |
| Encryption | CMK shown on workspace; test key rotation + cluster restart succeeds | Security / Platform |
| Audit | `system.access.audit` shows changes made by platform service principal | Platform |
