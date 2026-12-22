# Azure Foundation: seven-part source guidance (v4)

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

[Full source transcript](source/Azure_Databricks_Workspace_Source_Transcript.md).
