# Azure Databricks account, workspace and metastore hierarchy

> Enterprise reference design — illustrative regions, environment names and identifiers. This chapter describes the logical architecture, not a live production deployment.

![Azure Databricks account, workspace and metastore architecture](../diagrams/F-account-workspace-metastore.png)

## 1. Architecture and scope

The standard Azure Databricks deployment associates an account with a Microsoft Entra ID tenant, not with a single subscription. An account can manage workspaces across subscriptions in that tenant and across Azure regions. Each regional Unity Catalog metastore can serve multiple workspaces in that region within the account.

| Layer | Scope | Purpose |
|---|---|---|
| Microsoft Entra ID tenant | Organization directory | Identity source, users, groups and authentication |
| Management groups | Azure management hierarchy | Policy and subscription organization |
| Azure subscription | Azure resource and billing boundary | Hosts workspace resources; Azure RBAC governs resource access |
| Databricks account | Account associated with Entra tenant | Central users, groups, workspace assignments, regional metastores and account settings |
| Databricks workspace | Subscription, resource group and region | Runtime, notebooks, jobs, compute and workspace settings |
| Unity Catalog metastore | Databricks account and cloud region | Central metadata and data-governance object hierarchy |
| Catalog | Metastore | Logical environment/domain boundary |
| Schema, table, volume | Catalog / schema | Fine-grained data objects and privileges |

### Cardinality and example

- One Entra tenant can contain multiple Azure subscriptions.
- In the standard provisioning model, workspaces in those subscriptions use the same associated Databricks account ID. Do not assume a subscription creates a new Databricks account.
- A Databricks account can have one Unity Catalog metastore per region; a workspace is assigned to a metastore in its own region.
- Multiple catalogs can exist in each metastore; workspace-catalog bindings and Unity Catalog privileges control access.

| Subscription | Workspace | Azure region | Regional metastore | Example catalog |
|---|---|---|---|---|
| A | DEV | Canada Central | Canada Central | dev |
| B | PROD | Canada Central | Same Canada Central metastore | prod |
| B | DR | Canada East | Canada East metastore | dr |

DR in this example requires an independently designed data replication, recovery and testing strategy. A second workspace or metastore alone does not replicate data or metadata.

## 2. Provision and discover the account

1. Confirm the Entra directory and subscription in the Azure portal, and choose an approved region, resource group and workspace SKU.
2. Check the existing Azure Databricks account before deploying. Use [Azure Databricks Account Console](https://accounts.azuredatabricks.net) or the workspace's **Manage account** menu.
3. For first-time native Azure onboarding, create the initial Azure Databricks workspace in the portal and complete account onboarding. A Microsoft Entra Global Administrator establishes the first Databricks account admin when required. Subsequent account administrators can be delegated inside Databricks; Azure subscription Owner is not the same role.
4. If the tenant already has an associated Databricks account, provision the new workspace in the approved subscription rather than attempting to create a separate account.
5. In the account console, find the workspace and inspect the subscription and assigned metastore. Check Catalog to view account-level regional metastores.
6. If Unity Catalog is automatically enabled, the regional metastore may already exist or be created. Reuse an existing regional metastore when appropriate; enable auto-assignment for new workspaces or explicitly assign the workspace if needed.
7. Configure managed storage, storage credentials, external locations, catalog ownership, grants and workspace bindings according to the [platform engineer build guide](../docs/03-platform-engineer-build.md).

A non-native Databricks account (for example, AWS Databricks using Entra ID for automatic identity management) is not converted into Azure Databricks by connecting the identity provider.

## 3. Understand identifiers and roles

| Identifier | Where to verify | What it identifies |
|---|---|---|
| Entra Tenant ID | Azure portal > Microsoft Entra ID > Overview | Identity directory |
| Subscription ID | Azure portal > Subscriptions > target subscription | Resource and billing scope |
| Databricks Account ID | Azure Databricks account console > top-right user menu | Databricks account |
| Workspace ID / URL | Account console > Workspaces or workspace details | Specific Databricks workspace |
| Metastore ID | Account console > Catalog > regional metastore | Unity Catalog governance container |

Never equate the account ID with the subscription or tenant ID. Azure resource RBAC, Databricks account administration, workspace administration and Unity Catalog permissions are separate authorization layers. A user with access to one subscription does not automatically gain account admin, access to another workspace or access to its data.

| Role | Responsibility |
|---|---|
| Azure subscription/resource group Owner or Contributor | Azure workspace resource provisioning subject to RBAC and policy |
| Databricks account admin | Account settings, identity management, workspace access and regional metastore administration |
| Workspace admin | Workspace-scoped settings, permissions and compute governance |
| Metastore admin (optional on automatically enabled workspaces) | Delegated high-privilege Unity Catalog administration |
| Catalog owner / data governance role | Catalog grants, ownership and access boundaries |

## 4. Enterprise access and isolation

- Prefer Entra-managed groups and account-level automatic identity management for identities. Verify provisioning and workspace permissions separately; a visible group is not necessarily granted workspace access.
- Assign environments and personas explicitly to workspaces. Use workspace-catalog bindings with isolation enabled where required, and grant only the necessary Unity Catalog privileges.
- Same-region DEV and PROD workspaces may share a metastore without sharing data privileges. Keep catalog ownership, managed storage, service principals and deployment permissions separated.
- Choose a separate region for data residency, proximity, or recovery objectives. Use an appropriate sharing or replication design for cross-region access and validate the recovery plan.
- Deploy and configure the Azure resource layer separately from the Databricks account and Unity Catalog layers. Review the [Terraform design](../terraform/README.md) for responsibilities and state isolation.

## 5. Validation checklist

- [ ] Confirm tenant, subscription and region for every Azure workspace.
- [ ] Confirm each workspace belongs to the intended Databricks account.
- [ ] Verify actual metastore ID and region; confirm DEV and PROD share the intended regional metastore only where approved.
- [ ] Verify DR uses the correct regional metastore; test the separate recovery strategy before relying on it.
- [ ] Confirm account admins, workspace admins and catalog owners are explicitly delegated.
- [ ] Test authorized access to intended catalogs and denial of unauthorized cross-environment access.
- [ ] Record sanitized account/workspace/metastore mappings in the platform inventory; never commit real IDs, credentials or secrets.

## Editable sources and references

- [Original PNG](../diagrams/F-account-workspace-metastore.png)
- [Mermaid](../mermaid/F-account-workspace-metastore.mmd)
- [Graphviz source](../diagrams/F-account-workspace-metastore.dot) — regenerate using `dot -Tpng -Gdpi=150`.
- [Azure Databricks administration overview](https://learn.microsoft.com/azure/databricks/admin/admin-concepts)
- [Manage your Azure Databricks account](https://learn.microsoft.com/azure/databricks/admin/account-settings/)
- [Plan cloud tenant layout](https://learn.microsoft.com/en-us/azure/databricks/getting-started/starter-journey/before-you-start/cloud-tenant-ready)
- [Manage Unity Catalog metastores](https://learn.microsoft.com/en-us/azure/databricks/data-governance/unity-catalog/manage-metastore)
- [Design Unity Catalog architecture](https://learn.microsoft.com/en-us/azure/databricks/lakehouse-architecture/deployment-guide/unity-catalog)
