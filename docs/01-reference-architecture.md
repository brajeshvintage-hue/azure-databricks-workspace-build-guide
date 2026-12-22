# 1. Reference architecture (summary)

> Source-derived reference guidance. Not independently validated for a live environment; approve environment-specific changes before applying. [Full sanitized source](source/Azure_Databricks_Workspace_Source_Transcript.md).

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
