# Azure Databricks Workspace Build Guide

**Source transcript — 21 December 2026.** Transcribed from the supplied reference screenshots, preserving the original sections, tables, configuration names and architecture relationships. Names and examples specific to the organization are replaced by placeholders. CIDR prefix lengths are generic sizing examples; no actual network CIDRs or organization-specific IPs are recorded. Diagram descriptions are transcribed into text rather than reproducing the screenshot's visual layout; missing or cropped lines are flagged. This is source material, not an independently verified deployment specification.

A generic, role-based guide for designing and building an enterprise Azure Databricks workspace with Unity Catalog, private networking, and Entra ID identity. Placeholders: `<bu>` (business unit), `<env>` (dev / tst / prd), `<region>`.

## 0. How to use this guide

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

## 1. Reference architecture (summary)

- One Unity Catalog metastore per Azure region; all workspaces in that region attach to it.
- One workspace per business unit and environment (or one shared workspace per environment with catalog-level isolation — an architect decision).
- Workspaces are Premium tier, VNet-injected, with Secure Cluster Connectivity (no public IPs).
- Private Link: back-end (compute to control plane), front-end (users to workspace), and browser authentication.
- Serverless compute reaches customer storage through a Network Connectivity Configuration (NCC) with private endpoints.
- One ADLS Gen2 account per business unit and environment for Unity Catalog managed storage, accessed through a Databricks Access Connector (managed identity).
- Identity comes from Entra ID via automatic identity management; all access is granted to groups and service principals.
- Everything is deployed by Infrastructure as Code (Terraform `azurerm` + `databricks` providers) and Declarative Automation Bundles for workloads.

### 1.1 Architecture diagrams

The reference includes Mermaid diagrams for GitHub, Azure DevOps wiki, GitLab, VS Code (Markdown Preview Mermaid extension), Confluence (Mermaid macro), with export through https://mermaid.live. The relationships visible in those diagrams are preserved below.

#### Diagram A — End-to-end platform architecture

| Plane / group | Components in source |
|---|---|
| Corporate network / on-prem | Users — browser, BI tools; scheduler/orchestrator; on-prem source systems; corporate DNS (node names from visible arrows) |
| Microsoft Entra ID | Users and persona groups; service principals — mgmt, deploy, orch, bi; Conditional Access + MFA; PIM admin groups |
| CI/CD | Azure DevOps / GitHub; Terraform + Declarative Automation Bundles |
| Azure subscription — region; hub VNet | ExpressRoute / VPN gateway; Azure Firewall; DNS Private Resolver; private DNS zones — azuredatabricks, dfs, blob, vault, sql; front-end PE — `databricks_ui_api`; browser auth PE — `browser_authentication` |
| Spoke VNet — one per BU / env workspace | Host and container subnets — delegated, NSG; NAT gateway or UDR to firewall; PE subnet containing back-end PE `databricks_ui_api`, storage PEs dfs/blob, Key Vault PE, Synapse/SQL PE |
| BU resource group | ADLS Gen2 UC catalog storage; workspace storage account — firewall on; Access Connector managed identity; Key Vault CMK keys and secrets; Synapse/Azure SQL |
| Azure Databricks control plane | Workspace web app + REST API; SCC relay; account console (identity, NCC, metastore assignment); UC metastore — one per region |
| Databricks serverless compute plane | Serverless SQL warehouses, jobs, notebooks; NCC private endpoints |
| External SaaS / internet | Snowflake and other SaaS; PyPI/Maven or internal mirror |

**Diagram connections / numbered flows**

| # | Flow | Path | Port / protocol | Authentication |
|---|---|---|---|---|
| 1 | User to workspace UI / API | Corp network → ExpressRoute → hub → front-end PE | 443 HTTPS | Entra ID SSO |
| 2 | SSO sign-in and callback | Browser → Entra ID → browser auth PE | 443 HTTPS | Entra ID + Conditional Access, MFA |
| 3 | Scheduler triggers jobs | Corp network → front-end PE → REST API | 443 HTTPS | OAuth M2M or Entra token (orch SP), `CAN_MANAGE_RUN` |
| 4 | Driver / executor traffic | Container subnet within VNet | Any (VirtualNetwork) | Internal |
| 5 | Cluster to control plane | Host subnet → back-end PE → SCC relay | 443, 8443–8451 | Databricks-managed |
| 6 | Cluster to UC and workspace storage | Host subnet → storage PEs | 443 | UC credential vending via Access Connector managed identity |
| 7 | Cluster to on-prem sources | Host subnet → hub → ExpressRoute → on-prem firewall | Source port (e.g. HANA 3NN15) | UC connection credentials / secret scope |
| 8 | Cluster to SaaS and package repos | Host subnet → NAT / firewall → internet | 443 | Source-specific (e.g. Snowflake OAuth / key pair) |
| 9 | Serverless to storage | Serverless plane → NCC private endpoint | 443 | UC credential vending |
| 10 | UC to storage | Storage credential → Access Connector | n/a | Managed identity with Storage Blob Data Contributor |
| 11 | Control plane to Key Vault | Databricks control plane → Key Vault (trusted services) | 443 | AzureDatabricks first-party app / disk encryption identity |
| 12 | Identity sync | Entra ID → Databricks account | n/a | Automatic identity management |
| 13 | CI/CD deployment | Pipeline → Azure + Databricks APIs | 443 | Workload identity federation (OIDC, no [end cropped]) |

Other visible connections: corporate DNS → conditional forward → DNS Private Resolver → private DNS zones; host → SQL PE → Synapse/Azure SQL; NCC → UC ADLS and workspace storage; UC → storage credential → Access Connector → Storage Blob Data Contributor → ADLS; web app ↔ UC; web app → CMK, secret scopes → Key Vault PE → Key Vault; Entra users/groups and SPs → account console; Azure DevOps/GitHub → Terraform; Terraform → BU RG and spoke via azurerm; Terraform → account console and web app via databricks provider. First corporate subgraph is partially cropped; labels above use the visible flows.

#### Diagram B — Network topology (hub and spoke)

| Component | Source sizing and components |
|---|---|
| On-prem data center | Users, sources, DNS |
| Hub VNet | ExpressRoute / VPN gateway; AzureFirewallSubnet /26; DNS Private Resolver inbound /28 and outbound /28; transit PE subnet /27 (front-end PE, browser auth PE); private DNS zones linked to hub and spokes |
| DEV spoke — /23 | Host /25, container /25, PE /26 (back-end, storage, KV) |
| PRD spoke — /22 | Host /24, container /24, PE /26 (back-end, storage, KV, SQL) |

Connections: on-prem ↔ ExpressRoute ↔ gateway; gateway ↔ firewall; hub ↔ DEV and PRD spokes (VNet peering); DEV and PRD host → default route UDR → firewall; firewall → allow-listed internet egress (SaaS, package repos); on-prem → conditional forward privatelink zones → resolver → zones. The default route is expressed symbolically; no literal address ranges are published.

#### Diagram C — Identity and access model

| Group | Nodes |
|---|---|
| Microsoft Entra ID — source of truth | Persona groups per BU/env (owner, engineer, analyst, support); admin groups (account, metastore, workspace); Entra SPs (mgmt, deploy, orch, bi); PIM just-in-time admin membership; Conditional Access |
| Databricks account | Automatic identity management (AIM); account groups; service principals (Entra-managed + Databricks-managed jobs SP); account admin and metastore admin roles |
| Workspace — identity federated | Entitlements: workspace access, SQL access, no cluster create for users; object permissions: cluster policies, warehouses, jobs, dashboards; jobs and pipelines run as jobs SP |
| Unity Catalog | Workspace bindings (catalog, credential, location); grants (catalog, schema, table, volume); ownership (groups and SPs only); governed tags, ABAC, row filters, column masks |

Relationships: persona groups, admin groups and Entra SPs → AIM; PIM → admin groups; Conditional Access enforced at sign-in → workspace; AIM → account groups and account SPs; admin groups → admin roles; account groups → entitlements, permissions, grants; account SPs → permissions, run-as, grants and ownership; bindings → grants → ABAC.

**Authentication methods**

| Caller | Method | Notes |
|---|---|---|
| Interactive users | Entra ID SSO (OIDC) | Conditional Access, MFA; PATs disabled or restricted |
| BI tools (Power BI, Tableau) | OAuth U2M, or BI SP with OAuth M2M | Warehouse `CAN_USE`; `SELECT` on consumption schemas |
| External scheduler | OAuth M2M or Entra token | `CAN_MANAGE_RUN` on specific jobs |
| Jobs and pipelines | Run as Databricks-managed jobs SP | UC grants scoped to owned schemas |
| Compute to ADLS | UC credential vending | Access Connector managed identity |

#### Diagram D — Unity Catalog object hierarchy

- Metastore (one per region) → storage credential (Access Connector MI) → external location `<bu>_<env>_data`, external location `<bu>_<env>_landing` (file events).
- Metastore → catalog `<bu>_<env>` (isolated, bound to BU workspace); sandbox/POC catalog `byod_<env>`.
- Data external location → catalog through MANAGED LOCATION.
- Catalog → schemas `i_<source>` (ingestion), `c_<domain>` (curated), `p_<product>` (consumption) → tables, views, volumes, functions, models.
- Landing external location and ingestion schema → external volume (landing files).
- Metastore → connections (Synapse, Snowflake, JDBC) → foreign catalogs (read-only federation).
- Metastore → Delta Sharing (shares, recipients).

#### Diagram E — Deployment pipeline and Terraform layers

Pull request → Validate (fmt, tflint, policy scan) → Plan per changed layer → Apply dev → Apply tst → Manual approval → Apply prd.

Apply order within each environment: 00 foundation → 10 network → 20 workspace → 30 account → 40 Unity Catalog → 50 workspace config (last layer not visible in cropped diagram but stated in Section 3.7). Layer 50 → workloads via Declarative Automation Bundles.

## 2. Architect view — design decisions

The architect records each decision below before build starts. These decisions are hard or impossible to change later.

### 2.1 Workspace topology

| Decision | Options | Guidance |
|---|---|---|
| Workspace granularity | Per BU per env / shared per env | Per BU per env gives strongest isolation (network, cost, admin). Shared per env reduces operational overhead; isolate with catalog bindings. |
| Environments | dev, tst, prd (+ sandbox) | Keep tst identical to prd for security settings. |
| Regions | Primary + optional DR | One metastore per region. Cross-region data movement via Delta Sharing or deep clone. |
| Tier | Premium | Required for Unity Catalog, Private Link, CMK, compliance add-on. |

### 2.2 Naming standard

| Object | Pattern |
|---|---|
| Resource group | `<org>-<platform>-<bu>-dbw-<env>-rg` |
| Managed resource group | `<org>-<platform>-<bu>-dbw-<env>-mrg` |
| Workspace | `<org>-<platform>-<bu>-<env>-dbw` |
| VNet | `<org>-<platform>-<bu>-dbw-<env>-vnet` |
| Storage account (UC) | `<org><platform><bu><env>adls` (<=24 chars, lowercase) |
| Access Connector | `<org>-<platform>-<bu>-<env>-uc-ac` |
| Catalog | `<bu>_<env>` |
| Entra group | `<prefix>_<platform>_<bu>_<persona>_<env>` (no spaces) |
| Service principal | `sp-<org>-<platform>-<bu>-<env>-<purpose>` |

Company-specific example column omitted; generic patterns retained.

### 2.3 Network security posture

| Mode | Public network access | Required NSG rules | Private Link | Typical use |
|---|---|---|---|---|
| Basic | Enabled + IP access lists | AllRules | None | Sandbox only |
| Hybrid | Enabled + IP access lists | NoAzureDatabricksRules | Back-end | Dev |
| Fully private | Disabled | NoAzureDatabricksRules | Front-end + back-end + browser auth | Tst, Prd |

Additional decisions:
- Egress model: NAT gateway (simple, stable egress IPs) or UDR to central firewall (inspection, exfiltration control).
- Serverless: allowed or not; if allowed, NCC private endpoints and serverless egress control policy.
- Workspace storage firewall: enabled for tst/prd.

### 2.4 Capacity and IP sizing

- Each classic cluster node uses 1 IP in the host subnet and 1 IP in the container subnet.
- Usable IPs per subnet = 2^(32 - prefix) - 5.
- Required IPs = peak concurrent nodes × growth factor × 1.2 (overlap headroom).

| Subnet prefix | Max nodes |
|---|---:|
| /26 | 59 |
| /25 | 123 |
| /24 | 251 |
| /23 | 507 |
| /22 | 1019 |

Worked example — peak 40 nodes:

| Env | Growth | Required | Recommended subnets | VNet |
|---|---:|---:|---|---|
| dev | 1.5x | 72 | /25 host + /25 container | /23 |
| tst | 1.5x | 72 | /25 host + /25 container | /23 |
| prd | 2x | 96 | /24 host + /24 container (oversized; subnets are hard to change) | /22 |

Serverless compute (SQL warehouses, jobs, notebooks) does not consume VNet IPs.

### 2.5 Encryption and compliance

| Control | Protects | Recommendation |
|---|---|---|
| CMK — managed services | Notebooks, secrets, queries, dashboards, Git credentials (control plane) | prd (and tst for parity) |
| CMK — managed disks | Temporary data on cluster VM disks | prd |
| CMK — workspace (DBFS root) storage | Job results, SQL results, MLflow models | prd |
| Compliance security profile | Hardened image, TLS in cluster, enforced instance types, compliance standards (e.g. PCI-DSS, HIPAA, Canada Protected B) | Decide with Compliance; treat as permanent once enabled |
| Enhanced security monitoring + automatic cluster update | Host monitoring agents, scheduled patch restarts | prd |

### 2.6 Data and governance model
- Catalog = primary isolation unit, one per BU per env, with its own storage account.
- Metastore-level storage is optional and not recommended for new designs.
- Catalogs, storage credentials and external locations are bound (isolated) to their workspaces.
- Schema convention: `i_<source>` (ingestion), `c_<domain>` (curated), `p_<product>` (consumption); personal/POC work only in a sandbox catalog.
- Ownership by groups or service principals only; in prd only service principals write.
- Sensitive data: governed tags + ABAC policies, or row filters / column masks.

### 2.7 Identity model
- Source of truth: Entra ID, synced with automatic identity management (supports nested groups).
- Persona groups per BU per env: Data Owner, Ingestion Engineer, Data Engineer, Analyst, Support, Break-glass.
- Admin groups: Account Admin, Metastore Admin, Workspace (Platform) Admin — membership through PIM.
- Service principals: separate deploy (CI/CD) and run-as (jobs) identities per BU per env; workload identity federation for CI/CD.

### 2.8 Architect sign-off checklist
- [ ] Workspace topology, environments and regions agreed.
- [ ] Naming standard published.
- [ ] Network posture per environment agreed.
- [ ] IP plan sized and approved by Network.
- [ ] Encryption and compliance decisions approved by Security / Compliance.
- [ ] Catalog, schema and ownership model agreed with data owners.
- [ ] Persona groups and service principal model agreed with Identity team.
- [ ] Cost model: tagging standard, cluster policy limits, serverless usage.

## 3. Platform Engineer view — build steps

All steps should be implemented as code (Terraform) and run by a platform service principal from a protected pipeline.

### 3.1 Prerequisites (confirm before starting)
- Network handoff pack delivered and validated (Section 4).
- Resource group, Key Vault and keys available.
- Platform service principal with Contributor on the resource group, Network Contributor on the VNet (or custom role with `subnets/join/action` and `subnets/write`), Databricks account admin.

### 3.2 Create the workspace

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

Terraform (visible line): `databricks_metastore_assignment`, `databricks_default_namespace_setting`, `databricks_system_schema`, `databricks_storage_credential`, `databricks_external_location`, `databricks_catalog`, `databricks_workspace_binding`, [remaining list cropped].

### 3.6 Compute governance and workspace settings

- Cluster policies: personal, shared, job, power-user — with mandatory tags, auto-termination, allowed node types and max workers.
- SQL warehouses: serverless Pro per BU, with auto-stop and size limits; `CAN_USE` granted to groups.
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

## 4. Handoff to Network and Cloud teams

Send this section as the request pack. Fill in the values per workspace.

### 4.1 Cloud / Azure foundation request

| Item | Value to provide |
|---|---|
| Subscription | `<subscription>` per env (or per BU + env) |
| Resource group | Per naming standard |
| Resource providers | `Microsoft.Databricks`, `Microsoft.Network`, `Microsoft.Storage`, `Microsoft.KeyVault`, `Microsoft.ManagedIdentity` registered |
| vCPU quota | Per VM family used in cluster policies (e.g. Ddsv5, Edsv5) in `<region>` |
| Azure Policy | Exemption for Databricks managed resource group (tags, public IP, NIC policies) |
| RBAC | Platform SP: Contributor on RG; Network Contributor on VNet; User Access Administrator on storage accounts (for role assignments) |
| Key Vault | Soft delete + purge protection, RBAC mode, private endpoint, trusted Microsoft services allowed; RSA 2048/3072/4096 keys |

### 4.2 VNet and subnets

| Item | Requirement |
|---|---|
| VNet | Same region and subscription as workspace; address space /16 to /24; peered to hub |
| Host subnet | Sized per IP plan (min /26); delegated to `Microsoft.Databricks/workspaces`; dedicated to one workspace |
| Container subnet | Same size as host subnet; delegated to `Microsoft.Databricks/workspaces` |
| Private endpoint subnet | /27–/26; no delegation |
| NSG | One per workspace, attached to host and container subnets (Databricks manages required rules via delegation) |
| Service endpoint | `Microsoft.Storage` on host subnet (artifact downloads on Azure backbone) |

### 4.3 NSG rules (managed by Databricks — do not modify)

| Direction | Destination | Ports |
|---|---|---|
| Inbound | VirtualNetwork → VirtualNetwork | Any |
| Outbound | AzureDatabricks service tag | 443, 3306, 8443–8451 |
| Outbound | Storage | 443 |
| Outbound | EventHub | 9093 |
| Outbound | Sql | 3306 (legacy Hive metastore) |
| Outbound | VirtualNetwork | Any |

Customer-added rules: on-prem source ports, ports 111/2049 if outbound is restricted, deny rules on peered subnets.

### 4.4 Private Link

| Endpoint | Sub-resource | Location | DNS zone |
|---|---|---|---|
| Back-end | `databricks_ui_api` | Workspace VNet, PE subnet | `privatelink.azuredatabricks.net` |
| Front-end | `databricks_ui_api` | Hub / transit VNet | `privatelink.azuredatabricks.net` |
| Browser authentication | `browser_authentication` | Hub (one per region per DNS zone) | `privatelink.azuredatabricks.net` (`<region>.pl-auth`) |
| Workspace storage | `dfs`, `blob` | PE subnet | `privatelink.dfs.core.windows.net`, `privatelink.blob.core.windows.net` |
| UC storage accounts | `dfs`, `blob` | PE subnet or hub | Same as above |
| Key Vault | `vault` | PE subnet or hub | `privatelink.vaultcore.azure.net` |
| Synapse / Azure SQL (if used) | `Sql` / `sqlServer` | PE subnet or hub | `privatelink.sql.azuresynapse.net` / `privatelink.database.windows.net` |

### 4.5 DNS
- Link all private DNS zones to the hub (or workspace) VNet where Azure DNS resolves.
- Custom DNS / on-prem DNS: conditionally forward `azuredatabricks.net`, `privatelink.azuredatabricks.net`, storage and Key Vault privatelink domains to Azure DNS (Azure platform resolver [Azure DNS resolver address]) or DNS Private Resolver.
- Verify from on-prem and from a cluster that workspace and storage names resolve to private IPs.

### 4.6 Egress

**Option A — NAT gateway:** Attach to host and container subnets; provide the egress public IP(s) for SaaS allow-lists.

**Option B — UDR to firewall:** Route table on host and container subnets: default route `default IPv4 route` → `<firewall-private-ip>`.

Route exceptions (next hop Internet):

| Scenario | Routes |
|---|---|
| Without back-end Private Link | `AzureDatabricks`, `Storage.<Region>`, `EventHub.<Region>` service tags |
| With back-end Private Link | Metastore, artifact Blob storage, log Blob storage, Event Hubs (regional IPs / FQDNs, incl. paired region) |

Firewall allow-list: Databricks regional FQDNs, package repositories (PyPI, Maven, CRAN) or internal mirror, Entra ID endpoints.

### 4.7 Connectivity to source systems

| Source type | Path | Information to provide |
|---|---|---|
| On-prem databases (e.g. SAP HANA, Oracle, SQL Server) | Spoke → hub → ExpressRoute / VPN | Source host/IP, ports (e.g. HANA 3NN13/3NN15/3NN41+), allow host subnet CIDR (or NAT/firewall IP) on on-prem firewall |
| Azure PaaS (Synapse, Azure SQL) | Private endpoint | Resource ID, port 1433 |
| SaaS (e.g. Snowflake) | NAT / firewall egress or vendor Private Link | Egress IP for vendor network policy, port 443 |
| Serverless to on-prem / VNet resources | NCC private endpoint to Private Link Service + load balancer | Only if serverless must reach private sources |

### 4.8 Hub shared components

| Component | Size |
|---|---|
| Front-end / browser auth PE subnet | /27 |
| AzureFirewallSubnet (if firewall) | /26 |
| DNS Private Resolver inbound / outbound | /28 each |

### 4.9 Network handoff checklist (to return to Platform Engineering)

- [ ] VNet ID, host and container subnet names and CIDRs, PE subnet name.
- [ ] NSG ID and subnet associations.
- [ ] Subnet delegation to `Microsoft.Databricks/workspaces` confirmed.
- [ ] NAT gateway IP(s) or firewall private IP + route table ID.
- [ ] Private DNS zones created and linked; conditional forwarders in place.
- [ ] Firewall rules for Databricks, package repos and source systems applied.
- [ ] On-prem firewall rules for source systems applied.
- [ ] ExpressRoute / VPN routes advertised for Databricks subnets.

## 5. Validation (joint)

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

## 6. Operations after go-live

- Quarterly access review using `system.access` tables (principals, group membership, entitlements, grant history).
- Key rotation runbook and break-glass procedure tested.
- Capacity review: peak concurrent nodes vs subnet capacity (`system.compute.node_timeline`).
- Cost review by BU tags (`system.billing.usage`).
- Runtime and policy updates through IaC only; no manual changes in prd.

## 7. References

These links were transcribed from the source reference, not independently checked.

- [VNet injection](https://learn.microsoft.com/azure/databricks/security/network/classic/vnet-inject)
- [User-defined routes](https://learn.microsoft.com/azure/databricks/security/network/classic/udr)
- [Private Link concepts](https://learn.microsoft.com/azure/databricks/security/network/concepts/privatelink-concepts)
- [Custom DNS](https://learn.microsoft.com/azure/databricks/security/network/classic/custom-dns)
- [Workspace storage firewall](https://learn.microsoft.com/azure/databricks/security/network/storage/firewall-support)
- [Customer-managed keys](https://learn.microsoft.com/azure/databricks/security/keys/customer-managed-keys)
- [Compliance security profile](https://learn.microsoft.com/azure/databricks/security/privacy/security-profile)
- [Managed identities for UC storage](https://learn.microsoft.com/azure/databricks/connect/unity-catalog/cloud-storage/azure-managed-identities)
- [Unity Catalog best practices](https://learn.microsoft.com/azure/databricks/data-governance/unity-catalog/best-practices)
- [Identity best practices](https://learn.microsoft.com/azure/databricks/admin/users-groups/best-practices)
- [Service principals](https://learn.microsoft.com/azure/databricks/admin/users-groups/service-principals)


---

# Appendix A — Azure Foundation: seven-part source guidance (v4)

This appendix retains the earlier consolidated Word document, including details that overlap the main guide. It is a separate source transcription, not a technical correction to Sections 0–7.


Phase 1 • Workspace architecture guidance • Source transcription


The reference describes seven foundation parts, followed by hardening and a network-team handoff checklist. Actual workspace networking was not available for verification. This document preserves the supplied guidance, not independently verified configuration. Company-specific identifiers are replaced with placeholders; cropped text is marked.

## 1. Subscription and resource groups

- Layout: one subscription per environment (or per business unit and environment, depending on your landing-zone model). Inside it:
  - &lt;ORG&gt;-&lt;BU&gt;-DBW-&lt;ENV&gt;-RG holds the workspace, Access Connector, ADLS accounts, Key Vault and private endpoints.
  - &lt;ORG&gt;-&lt;BU&gt;-DBW-&lt;ENV&gt;-MRG is the managed resource group that Databricks creates and controls. Name it explicitly at deployment; otherwise it defaults to databricks-rg-*.
  - Keep the networking in the hub/spoke network resource group if your landing zone separates it.
- Resource providers to register: Microsoft.Databricks, Microsoft.Network, Microsoft.Storage, Microsoft.KeyVault, Microsoft.ManagedIdentity.
- Quotas: raise vCPU quotas for the VM families you’ll allow in cluster policies (for example Ddsv5 and Edsv5) in Canada Central.
- Azure Policy: the managed resource group has a deny assignment. Policies that require tags, deny public IPs or block NICs can stop clusters from starting. Exempt the managed resource group or set the tags through cluster policies.
- Permissions: the workspace creator needs Contributor on the resource group. They also need Network Contributor on the VNet, or a custom role with subnets/join/action and subnets/write (VNet injection).
## 2. VNet and subnets (VNet injection)

- VNet: same region (Canada Central) and same subscription as the workspace, with an address space between /16 and /24. Peer it to the hub VNet that has ExpressRoute or VPN to on-prem.
- Subnets:

| Subnet | Purpose | Size guidance | Delegation |
| --- | --- | --- | --- |
| snet-dbw-host (public) | One IP per cluster node | /26 at minimum; /24–/22 for prod | Microsoft.Databricks/workspaces |
| snet-dbw-container (private) | One IP per cluster node | Same size as the host subnet | Microsoft.Databricks/workspaces |
| snet-pe | Private endpoints (back-end Private… [cropped]) | /27–/26 | None |

- Capacity: each node uses one IP in each subnet, and Azure reserves 5 per subnet. That gives about 59 nodes at /26, 251 at /24 and 1,019 at /22.
- Rules: subnets can’t be shared across workspaces or host other resources, and the two Databricks subnets should be the same size.
### 2.1 VNet injection vs. subnet delegation

- VNet injection is the deployment model: classic compute runs in a VNet you own. At workspace creation, specify customVirtualNetworkId, customPublicSubnetName and customPrivateSubnetName.
- Delegation to Microsoft.Databricks/workspaces authorizes Databricks to manage required NSG rules and network intent policies and reserves the subnet for the workspace.

| Scenario | VNet owner | Subnet delegation needed |
| --- | --- | --- |
| Default (managed VNet) | Databricks, in the managed resource group | No manual delegation |
| VNet injection | Customer or network team | Yes, both host and container subnets |


Delegation alone does not inject anything; both subnets must be delegated and referenced during workspace creation. The source guidance states the VNet choice is fixed at creation.

### 2.2 Host subnet vs. container subnet


The source guidance describes each cluster VM as having two network cards (NICs), one in each subnet, consuming one IP per subnet per node.

- Host subnet (also called public): carries the VM’s own traffic.
  - Secure Cluster Connectivity to the control plane (via relay or back-end Private Link).
  - Cluster image and startup artifact downloads from Databricks Blob storage, plus log and Event Hubs traffic.
  - Outbound traffic from the node, including user code reaching ADLS, SAP HANA, Synapse, Snowflake, PyPI and Maven.
- Container subnet (also called private): carries traffic inside the cluster.
  - Databricks Runtime container (Spark driver and executors) runs on this NIC.
  - Driver–executor and executor–executor traffic (shuffle, broadcast, block transfer) stays inside the VNet.
  - Databricks blocks traffic between clusters, including clusters of other workspaces in the same VNet.

| Aspect | Host subnet | Container subnet |
| --- | --- | --- |
| Traffic | Control plane, artifact downloads, outbound to data sources and internet | Spark traffic within the cluster |
| Public IP | Only if SCC is disabled; with SCC both subnets are private | Never |
| NAT gateway | Required here (this is where egress leaves) | Attach too; the injection docs recommend both |
| Route table to firewall | Required | Associate too; docs say both subnets |
| Service endpoints (Storage, Sql, EventHub) | Enable here | Optional |
| On-prem / SaaS firewall allow-list | This CIDR, or the NAT/firewall IP | Not needed per the docs, though many teams add both |
| Sizing | 1 IP per node | 1 IP per node; keep both subnets the same size |

#### What this means for your network team:


1. Size both subnets for the peak number of cluster nodes across all clusters at once. A /24 gives about 251 nodes.


2. Put the NAT gateway, route table and NSG on both subnets, so that routing and rules don’t depend on which NIC a flow uses.


3. Enable a Storage service endpoint at least on the host subnet. It keeps artifact downloads on the Azure backbone, ahead of firewall routing. If a firewall or forced tunnel slows them, clusters fail with SLOW_IMAGE_DOWNLOAD.


4. For SAP HANA and Synapse, allow the host subnet CIDR if traffic goes over ExpressRoute/peering without NAT, or the NAT/firewall egress IP if it’s SNATed. To be safe, many teams allow both subnet CIDRs.


5. Serverless compute uses neither subnet; its outbound traffic goes through the NCC configuration described earlier.


Source note: Sections 2.1–2.2 and the network-team guidance reproduce the source screenshots, not independently verified requirements. NAT gateway and firewall routing are alternative egress designs in Section 6; the text preserves the original reference wording.

### 2.3 Subnet IP address and CIDR planning


Source: illustrative draft IP plan. The 40-node peak is an assumption, not measured; The source reports insufficient USE SCHEMA access on system.compute to confirm the peak. Two observed job clusters were estimated at about 12 nodes. Actual address ranges and business-unit identifiers are replaced with placeholders.

#### Sizing rules

- Each classic cluster node takes one IP in the host subnet and one in the container subnet.
- Usable IPs per subnet = 2^(32 − prefix) − 5; Azure reserves five.
- Required IPs = peak nodes × growth factor × 1.2. The extra 20% covers simultaneous startup/shutdown, retries and autoscaling spikes.
- Serverless SQL, jobs and notebooks use no customer VNet IPs. Classic SQL warehouses and classic pipelines do.

| Subnet size | Usable IPs (max nodes) |
| --- | --- |
| /26 | 59 |
| /25 | 123 |
| /24 | 251 |
| /23 | 507 |

#### Worked example (peak = 40 nodes)


| Env | Growth factor | Required IPs | Calculated fit | Recommended |
| --- | --- | --- | --- | --- |
| DEV | 1.5× | 40 × 1.5 × 1.2 = 72 | /25 (123) | /25 |
| TST | 1.5× | 72 | /25 (123) | /25 |
| PRD | 2× | 40 × 2 × 1.2 = 96 | /25 (123) | /24 (251); oversize production from the start |

#### Address plan


Replace placeholders with IPAM allocations and confirm no overlap with hub or on-premises networks. Reserve a regional /16, allocate a /21 per business unit, and within each BU allocate /23 for DEV and TST and /22 for PRD. Each spoke peers to the hub.


| BU | Env | VNet (spoke) | Host subnet | Container subnet | PE subnet | Spare |
| --- | --- | --- | --- | --- | --- | --- |
| A | DEV | &lt;A-DEV&gt;/23 | &lt;host&gt;/25 | &lt;container&gt;/25 | &lt;PE&gt;/26 | 192 addresses |
| A | TST | &lt;A-TST&gt;/23 | &lt;host&gt;/25 | &lt;container&gt;/25 | &lt;PE&gt;/26 | 192 addresses |
| A | PRD | &lt;A-PRD&gt;/22 | &lt;host&gt;/24 | &lt;container&gt;/24 | &lt;PE&gt;/26 | 448 addresses |
| B | DEV | &lt;B-DEV&gt;/23 | &lt;host&gt;/25 | &lt;container&gt;/25 | &lt;PE&gt;/26 | 192 addresses |
| B | TST | &lt;B-TST&gt;/23 | &lt;host&gt;/25 | &lt;container&gt;/25 | &lt;PE&gt;/26 | 192 addresses |
| B | PRD | &lt;B-PRD&gt;/22 | &lt;host&gt;/24 | &lt;container&gt;/24 | &lt;PE&gt;/26 | 448 addresses |
| C | DEV | &lt;C-DEV&gt;/23 | &lt;host&gt;/25 | &lt;container&gt;/25 | &lt;PE&gt;/26 | 192 addresses |
| C | TST | &lt;C-TST&gt;/23 | &lt;host&gt;/25 | &lt;container&gt;/25 | &lt;PE&gt;/26 | 192 addresses |
| C | PRD | &lt;C-PRD&gt;/22 | &lt;host&gt;/24 | &lt;container&gt;/24 | &lt;PE&gt;/26 | 448 addresses |
| Next BU | — | &lt;next&gt;/21 | — | — | — | — |

#### Private endpoint subnet


A /26 (59 usable IPs) per workspace. Typical endpoints: one back-end Private Link; dfs and blob for BU ADLS (2); dfs and blob for metastore storage if not reached through hub (2); one Key Vault; one Synapse; spare capacity for new sources.

#### Hub (shared, sized once)

- Front-end and browser-authentication private endpoints: one /27 for all workspaces (draft).
- AzureFirewallSubnet: /26.
- DNS Private Resolver: inbound and outbound /28 each.
#### Assumptions to confirm

- 40-node peak is per workspace; if total across BUs, split by BU share.
- One workspace per BU per environment; if BUs share a workspace, the source suggests a single /22 per environment.
- Growth factors 1.5× non-production and 2× production; raise if new sources are planned.
- BU C represents the additional catalog; omit if it is only a sandbox catalog.

Ask the account administrator for USE SCHEMA and SELECT on system.compute to replace the assumed peak with measured peak and 95th-percentile nodes per workspace. This is a source transcription, not an independently verified production IP plan.

## 3. Network security group

- One NSG per workspace, attached to both Databricks subnets. Databricks adds and manages these rules through the subnet delegation; don’t edit or delete them:

| Direction | Destination | Ports |
| --- | --- | --- |
| Inbound | VirtualNetwork → VirtualNetwork | Any |
| Outbound | AzureDatabricks service tag | 443, 3306, 8443–8451 |
| Outbound | Storage | 443 |
| Outbound | EventHub | 9093 |
| Outbound | Sql | 3306 (legacy Hive metastore) |
| Outbound | VirtualNetwork | Any |

- Your own rules:
  - If outbound traffic is restricted, open 111 and 2049 for some library installs.
  - Add allow rules for your on-prem ranges, such as SAP HANA, Synapse and Snowflake.
  - Add deny rules on NSGs of peered subnets so that other workloads can’t reach the clusters.
## 4. Private Link

- Prerequisites: Premium tier, Secure Cluster Connectivity (no public IP) and VNet injection.

| Type | Sub-resource | Where the endpoint lives | Purpose |
| --- | --- | --- | --- |
| Back-end (classic) | databricks_ui_api | snet-pe in the workspace VNet | Clusters → control plane |
| Front-end (inbound) | databricks_ui_api | Hub/transit VNet | Users (via ExpressRoute/VPN) → workspace UI/API |
| Browser authentication | browser_authentication | Hub/transit VNet | Single sign-on callback. One per region per DNS zone, usually on a dedicated “web-auth” workspace that nobody uses. |
| Storage | dfs and blob | snet-pe or hub | Each ADLS account (the metastore account plus one per catalog, e.g. &lt;catalog-a-storage&gt;, &lt;catalog-b-storage&gt;) |
| Key Vault | vault | snet-pe or hub | Key Vault-backed secret scopes, customer-managed keys |

- Workspace settings for full private access:
  - Public network access: Disabled.
  - Required NSG rules: NoAzureDatabricksRules, because back-end Private Link replaces the AzureDatabricks service-tag dependency.
- Serverless compute (your &lt;warehouse&gt; serverless SQL warehouse) doesn’t use the VNet.
  - Create a network connectivity configuration (NCC) in the account console and attach it to the workspace.
  - Add private endpoint rules for the dfs (and blob) sub-resources of each ADLS account, then approve the pending endpoints on each storage account (Connect ADLS to Unity Catalog).
  - Optionally add serverless egress control (Hardened connectivity).
## 5. DNS

- Private DNS zones, usually central in the hub and linked to the hub and spoke VNets:
  - privatelink.azuredatabricks.net (holds the workspace record and the canadacentral.pl-auth record)
  - privatelink.dfs.core.windows.net, privatelink.blob.core.windows.net
  - privatelink.vaultcore.azure.net
  - privatelink.sql.azuresynapse.net (Synapse, if reached by private endpoint)
- Custom DNS (on-prem DNS or Azure DNS Private Resolver): conditionally forward azuredatabricks.net, privatelink.azuredatabricks.net and the storage and Key Vault privatelink domains to [Azure DNS resolver address]. Without that forwarding, names resolve to public IPs and traffic quietly bypasses the private endpoints (Custom DNS best practices).
- Test with nslookup &lt;workspace&gt;.azuredatabricks.net from a cluster and from an on-prem machine. It should return a private IP.
## 6. Outbound traffic

- Explicit outbound is required: after March 31, 2026, new VNets must have an explicit outbound method.
- Option A, NAT gateway (simplest): attach it to both Databricks subnets. You get stable egress IPs to allow-list at SaaS sources such as Snowflake.
- Option B, UDR to Azure Firewall (central inspection): associate a route table with both Databricks subnets that sends default IPv4 route to the firewall’s private IP. Then add these Internet next-hop exceptions (UDR settings):

| Scenario | Required routes (next hop: Internet) |
| --- | --- |
| No Private Link | AzureDatabricks, Storage.CanadaCentral, EventHub.CanadaCentral service tags |
| With back-end Private Link | Metastore, artifact Blob storage, log Blob storage, Event Hubs (regional IPs/FQDNs) |

- Region-scoped tags: secondary artifact storage can sit in a paired region (Canada East), so check the region’s FQDN list.
- Firewall allow-list: add PyPI, Maven and CRAN (or your Artifactory/Nexus mirror) for library installs. Optionally add the Microsoft Entra ID service tag for Entra ID sign-in from clusters.
## 7. Paths to on-prem and other systems


| Source | Path | Ports / DNS |
| --- | --- | --- |
| SAP HANA (&lt;sap-connection&gt;) | Spoke → hub → ExpressRoute/VPN → on-prem | 3NN13 (system DB), 3NN15 (single-tenant SQL), 3NN41+ (tenant DBs), where NN is the instance number; on-prem firewall must allow the Databricks subnet CIDRs |
| Synapse (&lt;synapse-connection&gt;) | Private endpoint for the Sql sub-resource | 1433; privatelink.sql.azuresynapse.net |
| Snowflake (&lt;snowflake-connection&gt;) | NAT/firewall egress, or Snowflake Private Link | 443; add the NAT/firewall egress IP to the Snowflake network policy |

- Serverless to on-prem: classic clusters reach on-prem through VNet peering. Serverless can’t, so it needs an NCC private endpoint to a Private Link Service and load balancer in your VNet that fronts the on-prem target. Otherwise keep those connections on classic compute.
## 8. Key Vault and storage hardening

- Key Vault: RBAC mode, private endpoint, public access disabled, and “Allow trusted Microsoft services” on. The Databricks control plane reads Key Vault-backed secret scopes and customer-managed keys, so it needs that exception.
- ADLS:
  - Hierarchical namespace on, public access disabled, one account per business unit.
  - Add a resource-instance rule for the Access Connector, and give its managed identity Storage Blob Data Contributor.
  - Private endpoints for classic compute, and NCC endpoints for serverless.
## 9. Hand-off checklist for the network team

- VNet and subnet CIDRs (with IP plan), delegation, NSG, NAT gateway or route table
- Private endpoints (back-end, front-end, browser authentication, dfs, blob, vault), with DNS zones linked and forwarding set
- Firewall rules: Databricks service tags/FQDNs, library repositories, on-prem source ports
- Azure Policy exemption for the managed resource group, quotas raised, resource providers registered
- Test from a cluster: DNS returns private IPs; nc -vz to SAP HANA, Synapse and Snowflake succeeds; workspace UI loads only over the corporate network

---

# Appendix B — Original reference Mermaid definitions

These editable blocks reproduce the readable diagram snippets. The cropped corporate node declarations in A, conditional-access label in C and layer-50 label in E are reconstructed using the visible diagram arrows and accompanying text. Generic placeholder names are retained; internal group names and identifiers are removed. These are source diagrams, not verified connectivity or security requirements.

## Diagram A — End-to-end platform architecture

```mermaid
flowchart LR
    subgraph CORP["Corporate network / on-prem"]
        U["Users - browser, BI tools"]
        ORCH["Scheduler / orchestrator"]
        SRC["On-prem source systems"]
        ODNS["Corporate DNS"]
    end
    subgraph ENTRA["Microsoft Entra ID"]
        EUSR["Users and persona groups"]
        ESP["Service principals - mgmt, deploy, orch, bi"]
        CA["Conditional Access + MFA"]
        PIM["PIM - admin groups"]
    end
    subgraph CICD["CI/CD"]
        ADO["Azure DevOps / GitHub"]
        TF["Terraform + Declarative Automation Bundles"]
    end
    subgraph AZ["Azure subscription - region"]
        subgraph HUB["Hub VNet"]
            ER["ExpressRoute / VPN gateway"]
            FW["Azure Firewall"]
            DNSR["DNS Private Resolver"]
            PDNS["Private DNS zones - azuredatabricks, dfs, blob, vault, sql"]
            FEPE["Front-end PE - databricks_ui_api"]
            BAPE["Browser auth PE - browser_authentication"]
        end
        subgraph SPOKE["Spoke VNet - one per BU / env workspace"]
            HOST["Host subnet - delegated, NSG"]
            CONT["Container subnet - delegated, NSG"]
            NAT["NAT gateway or UDR to firewall"]
            subgraph PESN["Private endpoint subnet"]
                BEPE["Back-end PE - databricks_ui_api"]
                STPE["Storage PEs - dfs / blob"]
                KVPE["Key Vault PE"]
                SQLPE["Synapse / SQL PE"]
            end
        end
        subgraph RG["BU resource group"]
            ADLS["ADLS Gen2 - UC catalog storage"]
            WSST["Workspace storage account - firewall on"]
            AC["Access Connector - managed identity"]
            KV["Key Vault - CMK keys, secrets"]
            SYN["Synapse / Azure SQL"]
        end
    end
    subgraph DBX["Azure Databricks control plane"]
        WEB["Workspace web app + REST API"]
        SCC["Secure cluster connectivity relay"]
        ACCT["Account console - identity, NCC, metastore assignment"]
        UC["Unity Catalog metastore - one per region"]
    end
    subgraph SLS["Databricks serverless compute plane"]
        SQLW["Serverless SQL warehouses, jobs, notebooks"]
        NCC["NCC private endpoints"]
    end
    subgraph EXT["External SaaS / internet"]
        SNOW["Snowflake and other SaaS"]
        PKG["PyPI / Maven or internal mirror"]
    end
    U -->|"1 HTTPS over ExpressRoute"| ER
    ER --> FEPE --> WEB
    U -.->|"2 SSO sign-in"| CA
    U -.->|"2 SSO callback"| BAPE
    ORCH -->|"3 REST API, OAuth M2M"| FEPE
    ODNS -->|"conditional forward"| DNSR --> PDNS
    HOST ---|"4 intra-cluster Spark"| CONT
    HOST -->|"5 compute to control plane"| BEPE --> SCC
    HOST -->|"6 data access"| STPE
    STPE --> ADLS
    STPE --> WSST
    HOST -->|"7 JDBC via hub"| ER
    ER -->|"ExpressRoute"| SRC
    HOST --> SQLPE --> SYN
    HOST -->|"8 internet egress"| NAT
    NAT --> FW
    FW --> SNOW
    FW --> PKG
    SQLW --> NCC -->|"9 serverless private access"| ADLS
    NCC --> WSST
    UC -->|"10 storage credential"| AC
    AC -->|"Storage Blob Data Contributor"| ADLS
    WEB --- UC
    WEB -->|"11 CMK, secret scopes"| KVPE
    KVPE --> KV
    EUSR -->|"12 automatic identity management"| ACCT
    ESP --> ACCT
    ADO --> TF
    TF -.->|"13 workload identity federation"| ESP
    TF -->|"azurerm"| RG
    TF -->|"azurerm"| SPOKE
    TF -->|"databricks provider"| ACCT
    TF -->|"databricks provider"| WEB
```

## Diagram B — Network topology (hub and spoke)

```mermaid
flowchart TB
    ONP["On-prem data center - users, sources, DNS"]
    subgraph HUB["Hub VNet"]
        GW["ExpressRoute / VPN gateway"]
        FW["Azure Firewall - AzureFirewallSubnet /26"]
        RES["DNS Private Resolver - inbound /28, outbound /28"]
        TPE["Transit PE subnet /27 - front-end PE, browser auth PE"]
        ZONES["Private DNS zones linked to hub and spokes"]
    end
    subgraph SDEV["Spoke - BU dev workspace /23"]
        DH["Host /25"]
        DC["Container /25"]
        DP["PE /26 - back-end, storage, KV"]
    end
    subgraph SPRD["Spoke - BU prd workspace /22"]
        PH["Host /24"]
        PC["Container /24"]
        PP["PE /26 - back-end, storage, KV, SQL"]
    end
    ONP <-->|"ExpressRoute"| GW
    GW --- FW
    HUB <-->|"VNet peering"| SDEV
    HUB <-->|"VNet peering"| SPRD
    DH -->|"UDR default IPv4 route"| FW
    PH -->|"UDR default IPv4 route"| FW
    FW -->|"allow-listed egress"| NET["Internet - SaaS, package repos"]
    ONP -->|"conditional forward privatelink zones"| RES
    RES --- ZONES
```

## Diagram C — Identity and access model

```mermaid
flowchart TB
    subgraph ENTRA["Microsoft Entra ID - source of truth"]
        PG["Persona groups per BU / env - owner, engineer, analyst, support"]
        AGR["Admin groups - account, metastore, workspace"]
        ESP["Entra SPs - mgmt, deploy, orch, bi"]
        PIM["PIM - just-in-time admin membership"]
        CA["Conditional Access + MFA"]
    end
    subgraph ACCOUNT["Databricks account"]
        AIM["Automatic identity management"]
        AG["Account groups"]
        ASP["Service principals - Entra-managed + Databricks-managed jobs SP"]
        ROLES["Account admin, metastore admin"]
    end
    subgraph WS["Workspace - identity federated"]
        ENT["Entitlements - workspace access, SQL access, no cluster create for users"]
        PERM["Object permissions - cluster policies, warehouses, jobs, dashboards"]
        RUNAS["Jobs and pipelines run as jobs SP"]
    end
    subgraph UCG["Unity Catalog"]
        BIND["Workspace bindings - catalog, credential, location"]
        GR["Grants - catalog, schema, table, volume"]
        OWN["Ownership - groups and SPs only"]
        ABAC["Governed tags, ABAC, row filters, column masks"]
    end
    PG --> AIM
    AGR --> AIM
    ESP --> AIM
    PIM --> AGR
    CA -.->|"enforced at sign-in"| WS
    AIM --> AG
    AIM --> ASP
    AGR --> ROLES
    AG --> ENT
    AG --> PERM
    AG --> GR
    ASP --> PERM
    ASP --> RUNAS
    ASP --> GR
    ASP --> OWN
    BIND --> GR
    GR --> ABAC
```

## Diagram D — Unity Catalog object hierarchy

```mermaid
flowchart TB
    MS["Metastore - one per region"]
    SC["Storage credential - Access Connector MI"]
    ELD["External location - bu_env_data"]
    ELL["External location - bu_env_landing, file events"]
    CAT["Catalog bu_env - isolated, bound to BU workspace"]
    SBX["Catalog byod_env - sandbox / POC"]
    S1["Schema i_source - ingestion"]
    S2["Schema c_domain - curated"]
    S3["Schema p_product - consumption"]
    OBJ["Tables, views, volumes, functions, models"]
    VOL["External volume - landing files"]
    CONN["Connections - Synapse, Snowflake, JDBC"]
    FC["Foreign catalogs - read-only federation"]
    DS["Delta Sharing - shares, recipients"]
    MS --> SC
    SC --> ELD
    SC --> ELL
    MS --> CAT
    MS --> SBX
    ELD -->|"MANAGED LOCATION"| CAT
    CAT --> S1
    CAT --> S2
    CAT --> S3
    S1 --> OBJ
    S2 --> OBJ
    S3 --> OBJ
    ELL --> VOL
    S1 --> VOL
    MS --> CONN
    CONN --> FC
    MS --> DS
```

## Diagram E — Deployment pipeline and Terraform layers

```mermaid
flowchart LR
    PR["Pull request"] --> VAL["Validate - fmt, tflint, policy scan"]
    VAL --> PLAN["Plan per changed layer"]
    PLAN --> DEV["Apply dev"]
    DEV --> TST["Apply tst"]
    TST --> APPR{"Manual approval"}
    APPR --> PRD["Apply prd"]
    subgraph LAYERS["Apply order within each environment"]
        L0["00 foundation"] --> L1["10 network"] --> L2["20 workspace"] --> L3["30 account"] --> L4["40 unity catalog"] --> L5["50 workspace config"]
    end
    DEV -.-> LAYERS
    L5 --> DAB["Workloads via Declarative Automation Bundles"]
```
