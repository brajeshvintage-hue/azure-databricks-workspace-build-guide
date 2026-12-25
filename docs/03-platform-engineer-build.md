# 3. Platform Engineer view — build steps

> Reference design — validate environment-specific settings before implementation. [Complete workspace build guide](reference/workspace-build-guide.md).

All steps should be implemented as code (Terraform) and run by a platform service principal from a protected pipeline.

### 3.1 Prerequisites (confirm before starting)
- Network handoff pack delivered and validated (Section 4).
- Resource group, Key Vault and keys available.
- Platform service principal with Contributor on the resource group, Network Contributor on the VNet (or custom role with `subnets/join/action` and `subnets/write`), Databricks account admin.

### 3.2 Account discovery and workspace provisioning

Before creating the workspace, confirm the Entra tenant, existing Databricks account ID, target subscription and regional metastore. See [Account, workspace and metastore hierarchy](../architectures/F-account-workspace-metastore.md) for the complete architecture, cross-subscription example, account onboarding and validation checklist.

#### Create the workspace

| Setting | Value | Terraform (`azurerm_databricks_workspace`) |
|---|---|---|
| SKU | premium | `sku` |
| Managed resource group | Per naming standard | `managed_resource_group_name` |
| VNet injection | VNet ID + host/container subnet names + NSG associations | `custom_parameters.virtual_network_id`, `public_subnet_name`, `private_subnet_name`, `*_network_security_group_association_id` |
| Secure Cluster Connectivity | true | `custom_parameters.no_public_ip` |
| Public network access | Per posture | `public_network_access_enabled` |
| Required NSG rules | Per posture | `network_security_group_rules_required` |
| Workspace storage account | Custom name, ZRS/GRS | `custom_parameters.storage_account_name`, `storage_account_sku_name` |
| Infrastructure encryption | prd | `infrastructure_encryption_enabled` |
| CMK managed services / disks | Key Vault key IDs | `managed_services_cmk_key_vault_key_id`, `managed_disk_cmk_key_vault_key_id` |
| Storage firewall | Enabled for tst/prd | `access_connector_id`, `default_storage_firewall_enabled` |
| Compliance add-on | Per decision | `enhanced_security_compliance { ... }` |

Post-deployment:
1. Grant generated disk-encryption identity and workspace storage identity access to Key Vault keys (Key Vault Crypto Service Encryption User), then enable managed disk and DBFS root CMK.
2. Request PE creation from Network (back-end, front-end, browser auth, workspace storage dfs/blob) — or create via IaC if delegated.
3. Create NCC in account console, attach to workspace, add PE rules for storage, approve on each storage account.
4. Disable legacy features (DBFS mounts, Hive metastore, no-isolation clusters).

### 3.3 Identity

1. Enable automatic identity management in the account console (or migrate from SCIM; never use workspace-level SCIM).
2. Assign the account-admin group; set the metastore-admin group.
3. Add persona groups and service principals to each workspace with entitlements. Remove `allow-cluster-create` from the workspace `users` group. Give compute access through cluster policy permissions and warehouse `CAN_USE`.
4. Service principals:

| Service principal | Type | Purpose | Permissions |
|---|---|---|---|
| `sp-...-mgmt-<tier>` | Entra-managed | Platform Terraform | Account admin, metastore admin; separate non-prod and prod |
| `sp-...-<bu>-<env>-deploy` | Entra-managed + workload identity federation | Bundle / CI/CD deploys | Owner of deployed objects; Service Principal User on run-as SP; minimal data access |
| `sp-...-<bu>-<env>-jobs` | Databricks-managed | Job / pipeline run-as | UC write on owned schemas; cluster policy and warehouse use |
| `sp-...-<bu>-<env>-orch` | Entra-managed | External scheduler triggers | `CAN_MANAGE_RUN` on specific jobs only |
| `sp-...-<bu>-<env>-bi` | Either | BI tool connections | Warehouse `CAN_USE`; `SELECT` on consumption schemas |

5. Disable PATs for users (or restrict via token permissions); store any unavoidable OAuth secrets in Key Vault with rotation.

### 3.4 Storage for Unity Catalog

Per BU per env:

1. ADLS Gen2 storage account:

| Setting | Value |
|---|---|
| Kind | StorageV2, Standard |
| Hierarchical namespace | Enabled |
| Redundancy | dev: LRS/ZRS; prd: ZRS/GZRS |
| Public network access | Disabled |
| Minimum TLS | 1.2 |
| Anonymous blob access | Disabled |
| Shared key access | Disable after testing tools |
| Soft delete | 7–30 days |
| Lifecycle rules | None on UC managed container |
| Resource lock | CanNotDelete |

2. Containers: `data` (UC managed storage, UC-only access), `landing` (raw files), optional `external`.
3. Access Connector (system- or user-assigned identity) in BU resource group (not managed RG).
4. Role assignments for Access Connector identity:

| Role | Scope | Purpose |
|---|---|---|
| Storage Blob Data Contributor | Storage account (or Delegator on account + Data Contributor on container) | Data access |
| Storage Queue Data Contributor | Storage account | File events |
| Storage Account Contributor | Storage account | Auto-create file event queues |
| EventGrid EventSubscription Contributor | Resource group | Auto-create Event Grid |

5. Storage firewall: resource-instance rule for `Microsoft.Databricks/accessConnectors`; private endpoints for dfs and blob; NCC rules for serverless.

### 3.5 Unity Catalog

1. Assign workspace to regional metastore and set its default catalog.
2. Enable system schemas (`access`, `billing`, `compute`, `lakeflow`, `query`, `storage`) and grant a platform-ops group access.
3. Create objects in order, each owned by a group and bound to BU workspaces:

| Order | Object | Key settings |
|---|---|---|
| 1 | Storage credential | Access Connector ID; isolated to BU workspaces |
| 2 | External location `<bu>_<env>_data` | `CREATE MANAGED STORAGE` for catalog owner only |
| 3 | External location `<bu>_<env>_landing` | File events on; `READ FILES` for ingestion SPs |
| 4 | Catalog `<bu>_<env>` | `MANAGED LOCATION` = data location; owner = data owner group; isolated + bound |
| 5 | Schemas | Owner = deploy SP (prd) or engineering group (dev) |
| 6 | Grants | Per persona matrix below |
| 7 | Connections / foreign catalogs | Owned by platform group; narrow `USE CONNECTION` |

Grant matrix (per BU):

| Persona | dev | prd |
|---|---|---|
| Data owner | `MANAGE` on catalog | `MANAGE` on catalog |
| Ingestion / data engineer | `USE CATALOG`, `CREATE SCHEMA`, `CREATE TABLE`, `MODIFY`, `SELECT` | `USE CATALOG`, `USE SCHEMA`, `SELECT` |
| Deploy / jobs SP | Owner of schemas | Owner of schemas; only writers |
| Analyst | `SELECT` on curated and consumption schemas | `SELECT` on consumption schemas |
| Support | `BROWSE` | `BROWSE` |
| All account users | `BROWSE` on catalog (optional) | Same |

Example Terraform resources (non-exhaustive): `databricks_metastore_assignment`, `databricks_default_namespace_setting`, `databricks_system_schema`, `databricks_storage_credential`, `databricks_external_location`, `databricks_catalog`, `databricks_workspace_binding`.

### 3.6 Compute governance and workspace settings

- Cluster policies: personal, shared, job, power-user — with mandatory tags, auto-termination, allowed node types and max workers.
- SQL warehouses: Serverless per BU when supported and approved, or Pro for classic networking requirements; configure auto-stop and sizing limits and grant `CAN USE` to approved groups.
- For regulated financial services, select policies by workload (shared development, limited personal exploration, Dedicated risk modelling, scheduled reconciliation, or classic pipeline compute). Use policy CAN USE, approved runtime and node sizes, DBU/hour and per-user resource limits, mandatory chargeback tags, approved libraries and compliance review. BI users need SQL warehouse access, not unrestricted classic compute.
- [Financial services compute policy scenarios and JSON examples](https://github.com/brajeshvintage-hue/azure-databricks-reference-architecture/blob/main/docs/enterprise-platform-implementation-walkthrough.md#financial-services-compute-policy-scenarios) — companion operational lab with architecture diagram and tests. [Client connectivity runbook](https://github.com/brajeshvintage-hue/azure-databricks-reference-architecture/blob/main/docs/databricks-client-connectivity-runbook.md).
- Workspace settings: IP access lists (if public), token lifetime limits, audit/diagnostic log delivery, automatic cluster update maintenance window, Git folders.
- Workloads deployed with Declarative Automation Bundles (dev / tst / prd targets), run as service principals.

### 3.7 Terraform module layout

Split the platform into layers. Each layer has its own state file, its own pipeline stage, and its own identity, so a change to one layer cannot accidentally destroy another. Workloads (jobs, pipelines, dashboards) are not in Terraform; they are deployed with Declarative Automation Bundles.

#### Layers

| Layer | Scope | Provider(s) | Run by | Owner | Change frequency |
|---|---|---|---|---|---|
| 00-foundation | Resource groups, Key Vault, keys, policy exemptions | azurerm | Cloud / platform SP | Cloud team | Rare |
| 10-network | VNet, subnets, NSG, NAT / route table, private endpoints, DNS links | azurerm | Network SP | Network team | Rare |
| 20-workspace | Workspace, Access Connector, UC storage accounts, role assignments, CMK wiring | azurerm | Platform SP | Platform | Rare |
| 30-account | Metastore assignment, NCC, account groups/SPs, workspace permission assignment, system schemas | databricks (account-level) | Platform mgmt SP (account admin) | Platform | Occasional |
| 40-unity-catalog | Storage credentials, external locations, catalogs, bindings, schemas, grants, connections | databricks (workspace-level, metastore admin) | Platform mgmt SP | Platform | Frequent |
| 50-workspace-config | Cluster policies, SQL warehouses, workspace settings, IP access lists, entitlements, secret scopes | databricks (workspace-level) | Platform SP (workspace admin) | Platform | Frequent |

If Network uses its own repo or tooling, layer 10 is delivered by them and outputs (subnet IDs, NSG association IDs, PE subnet ID) are passed to layer 20 through remote state or a variables file.

#### Repository structure

```text
databricks-platform/
  modules/
    rg-foundation/           # resource group, Key Vault, CMK keys, locks
    dbw-network/             # VNet, host/container/PE subnets, delegation, NSG, NAT or UDR
    dbw-private-link/        # back-end, front-end, browser-auth PEs + DNS records
    dbw-workspace/           # azurerm_databricks_workspace + CMK + storage firewall
    uc-storage/              # ADLS Gen2 account, containers, PEs, Access Connector, role assignments
    account-ncc/             # NCC + private endpoint rules + workspace binding
    account-identity/        # account groups, service principals, workspace assignments
    uc-catalog/              # storage credential, external locations, catalog, bindings, schemas, grants
    uc-connection/           # Lakehouse Federation connections + foreign catalogs
    ws-compute-governance/   # cluster policies, SQL warehouses, permissions
    ws-settings/             # workspace conf, IP access lists, token settings, entitlements
  live/
    <region>/
      shared/
        hub-dns/             # private DNS zones, browser-auth PE (once per region)
        metastore/           # metastore settings, system schemas (once per region)
      <bu>/
        dev/
          00-foundation/
          10-network/
          20-workspace/
          30-account/
          40-unity-catalog/
          50-workspace-config/
        tst/ ...
        prd/ ...
  pipelines/
    azure-pipelines.yml      # or .github/workflows/
  policies/
    cluster-policies/*.json  # policy definitions as data files
  docs/
```

Each folder under `live/` is one Terraform root module with:

| File | Purpose |
|---|---|
| `backend.tf` | Remote state key, e.g. `<region>/<bu>/<env>/20-workspace.tfstate` |
| `providers.tf` | Provider configuration and authentication (workload identity federation) |
| `main.tf` | Calls to modules only — no raw resources |
| `variables.tf` / `terraform.tfvars` | Environment-specific values (CIDRs, names, SKUs, flags) |
| `outputs.tf` | Values consumed by the next layer |
| `data.tf` | `terraform_remote_state` or data sources for upstream outputs |

#### Module contracts (key inputs and outputs)

| Module | Key inputs | Key outputs |
|---|---|---|
| dbw-network | `vnet_cidr`, `host_cidr`, `container_cidr`, `pe_cidr`, `egress_mode` (nat / udr), `firewall_ip`, `hub_vnet_id` | `vnet_id`, `host_subnet_name`, `container_subnet_name`, `*_nsg_association_id`, `pe_subnet_id` |
| dbw-private-link | `workspace_id`, `pe_subnet_id`, `dns_zone_ids`, `enable_frontend`, `enable_browser_auth` | Private endpoint IDs and IPs |
| dbw-workspace | Naming inputs, network outputs, `public_network_access`, `nsg_rules_required`, CMK key IDs, `enable_storage_firewall`, `compliance` object | `workspace_id`, `workspace_url`, `workspace_resource_id`, disk/storage identities |
| uc-storage | `bu`, `env`, `containers`, `replication`, `pe_subnet_id`, `enable_file_events` | `storage_account_id`, `container_urls`, `access_connector_id` |
| account-ncc | `region`, `workspace_ids`, `storage_targets` | `ncc_id`, pending PE connection names (to approve) |
| account-identity | `groups` (Entra external IDs), `service_principals`, `workspace_assignments` | Principal IDs |
| uc-catalog | `catalog_name`, `access_connector_id`, `data_url`, `landing_url`, `owner_group`, `bound_workspaces`, `schemas`, `grants` map | Catalog/schema names |
| ws-compute-governance | Policy JSON files, warehouse specs, permission maps | Policy IDs, warehouse IDs |

#### Providers and authentication

| Provider alias | Host | Identity | Used by layers |
|---|---|---|---|
| `azurerm` | Azure subscription | Entra SP via workload identity federation | 00, 10, 20 |
| `databricks.account` | `https://accounts.azuredatabricks.net` + `account_id` | Platform mgmt SP (account admin) | 30, shared/metastore |
| `databricks.workspace` | Workspace URL (from layer 20 output) | Platform mgmt SP (workspace admin + metastore admin) | 40, 50 |

Use separate management SPs for non-prod and prod. Prod SP only usable from the protected prod pipeline environment.

#### State management
- Remote state in a dedicated, private Azure Storage account (blob versioning and soft delete on, public access disabled, resource lock).
- One container per environment tier (non-prod, prod) with RBAC so non-prod pipeline cannot read or write prod state.
- State key per layer: `<region>/<bu>/<env>/<layer>.tfstate`.
- State locking via blob lease (native to the azurerm backend).

#### Pipeline stages

| Stage | Trigger | Gate |
|---|---|---|
| Validate | Pull request | `terraform fmt -check`, `validate`, `tflint`, policy-as-code scan (Checkov / tfsec / OPA) |
| Plan | Pull request | Plan per changed layer posted to the PR |
| Apply dev | Merge to main | Automatic |
| Apply tst | After dev succeeds | Automatic or approval |
| Apply prd | After tst succeeds | Manual approval (architect / platform lead); change ticket |

Apply layers in order (00 → 50). A plan that shows a destroy or replace of the workspace, storage account, metastore assignment or catalog must fail the pipeline unless explicitly approved.

#### Conventions
- Pin provider and module versions (`required_providers`, module `?ref=vX.Y.Z`).
- Add `lifecycle { prevent_destroy = true }` to workspaces, storage accounts, Key Vaults, catalogs and storage credentials.
- Apply mandatory tags (`bu`, `env`, `cost_center`, `owner`, `data_classification`) through a shared `locals` block.
- Prefer `databricks_grants` (authoritative) once all grants are in code; use `databricks_grant` (additive) during migration from manual setup.
- Import existing resources (`terraform import` / `import` blocks) before managing them; never recreate.
- No secrets in code or tfvars; reference Key Vault or pipeline secret stores.
- Manual changes in tst/prd are not allowed; detect drift with a scheduled `terraform plan`.

#### Split between Terraform and Declarative Automation Bundles

| Managed by Terraform (platform) | Managed by Declarative Automation Bundles (workloads) |
|---|---|
| Azure resources, workspace, network | Jobs, Lakeflow pipelines |
| Metastore assignment, NCC, identities | Notebooks, Python packages, SQL files |
| Catalogs, schemas, external locations, grants | Dashboards, alerts |
| Cluster policies, warehouses, workspace settings | Job-level permissions and run-as |
| Connections, secret scopes | Model serving and app definitions (optional) |
