# Configuring outbound connectivity from Azure subnets to on-premises networks

Use this pattern to open an approved destination port from an Azure workload subnet through a central firewall in the connectivity subscription and ExpressRoute private peering. Oracle JDBC is one example.

## Combined configuration

![NSG, UDR and Firewall](../diagrams/nsg-udr-firewall-portal-mockup.svg)

## NSG configuration

![NSG outbound rule](../diagrams/nsg-portal-mockup.svg)

## UDR configuration

![UDR route](../diagrams/udr-portal-mockup.svg)

## Azure Firewall configuration

![Azure Firewall network rule portal mock-up](../diagrams/firewall-network-rule-portal-mockup.svg)

This is an illustrative portal mock-up, not a live screenshot. Navigate to Firewall Policy → Network rules → Add a rule collection. Set the collection action to Allow and choose an available priority. The network rule permits TCP 1521 from the approved compute subnet to the Oracle private IP.

## End-to-end connectivity

| Control | Configuration | Purpose |
|---|---|---|
| NSG outbound rule | Source: COMPUTE_SUBNET_CIDR; destination: ORACLE_PRIVATE_IP; TCP 1521; Allow | Permit the required flow |
| UDR | Destination: ORACLE_NETWORK_CIDR; next hop: Virtual appliance; address: HUB_FIREWALL_PRIVATE_IP | Steer traffic to the hub firewall |
| Azure Firewall | Network rule shown above | Centrally authorize and log the flow |
| ExpressRoute and on-premises routing | Confirm forward and symmetric return routes, gateway transit and on-premises firewall permission | Provide private connectivity |
| DNS | Resolve the Oracle hostname to its private address | Reach the correct destination |

Check effective routes: a default route may lose to a more-specific BGP route. Verify existing NSG priorities, firewall policy and required platform connectivity. An allow rule alone does not block other traffic. Validate DNS, TCP connectivity, firewall logs and JDBC authentication. All addresses are placeholders. The design is not a tested deployment.

The same pattern applies to SQL Server, SAP HANA and SFTP using their approved ports and destinations.

References: [Azure Firewall rule processing](https://learn.microsoft.com/en-us/azure/firewall/rule-processing), [Azure routing](https://learn.microsoft.com/en-us/azure/virtual-network/virtual-networks-udr-overview).
