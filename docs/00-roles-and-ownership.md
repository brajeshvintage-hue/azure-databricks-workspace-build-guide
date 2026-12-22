# 0. How to use this guide

> Source-derived reference guidance. Not independently validated for a live environment; approve environment-specific changes before applying. [Full sanitized source](source/Azure_Databricks_Workspace_Source_Transcript.md).

| Role | Owns | Section |
|---|---|---|
| Solution / Data Platform Architect | Target design, standards, decisions, sign-off | 2 |
| Platform Engineer (Databricks) | Build, automation (IaC), Unity Catalog, identity wiring, validation | 3 |
| Network Team | VNet, subnets, NSG, Private Link, DNS, egress, firewall, on-prem routing | 4 (handoff) |
| Cloud / Azure Foundation Team | Subscriptions, resource groups, policy, quotas, RBAC | 4.1 |
| Security / Identity Team | Entra ID groups, PIM, Conditional Access, Key Vault keys | 3.3, 3.5 |

### End-to-end sequence
1. Architect completes the design decisions (Section 2) and signs off.
2. Cloud and Network teams deliver the foundation from the handoff pack (Section 4).
3. Platform Engineer deploys the workspace, storage, Unity Catalog, identity and compute governance (Section 3).
4. Joint validation (Section 5), then onboarding of business units.

### RACI summary

| Activity | Architect | Platform Eng | Network | Cloud | Security |
|---|---|---|---|---|---|
| Workspace topology and naming | A | R | C | C | C |
| IP plan and subnet sizing | A | C | R | I | I |
| VNet, NSG, NAT / firewall, UDR | C | C | R/A | I | C |
| Private Link and DNS | A | C | R | I | C |
| Workspace deployment (IaC) | C | R/A | I | C | I |
| Storage accounts and Access Connector | A | R | C | C | I |
| Unity Catalog metastore, catalogs, grants | A | R | I | I | C |
| Entra groups, PIM, Conditional Access | C | C | I | I | R/A |
| Cluster policies, warehouses | A | R | I | I | I |

R = Responsible; A = Accountable; C = Consulted; I = Informed.
