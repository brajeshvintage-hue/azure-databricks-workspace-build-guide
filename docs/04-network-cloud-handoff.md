# 4. Handoff to Network and Cloud teams

> Source-derived reference guidance. Not independently validated for a live environment; approve environment-specific changes before applying. [Full sanitized source](source/Azure_Databricks_Workspace_Source_Transcript.md).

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
