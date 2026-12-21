# Terraform deployment architecture

> Design only. No deployable Terraform modules, credentials, environment values or pipeline definitions are included at this stage. This layout and interface contract are transcribed from the source guide and have not been tested.

![Six-layer deployment design](../diagrams/E-deployment.png)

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

[Build sequence and workspace configuration](../docs/03-platform-engineer-build.md).
