# 2. Architect view — design decisions

> Source-derived reference guidance. Not independently validated for a live environment; approve environment-specific changes before applying. [Full sanitized source](source/Azure_Databricks_Workspace_Source_Transcript.md).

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
