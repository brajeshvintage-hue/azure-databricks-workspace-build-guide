# Azure Databricks Enterprise Workspace Build Guide

An architecture-first project for designing, provisioning, governing and operating a secure Azure Databricks workspace. A practical reference for solution architects, platform engineers, Azure network teams, cloud foundation teams and identity administrators.

![Azure Databricks platform architecture](diagrams/A-platform-architecture.png)

## Architecture views

Five original Azure-style views, with source Mermaid definitions, editable diagrams.net files and high-resolution PNG/SVG exports.

| View | Architecture chapter | Diagram | Editable sources |
|---|---|---|---|
| A | [End-to-end platform](architectures/A-platform-architecture.md) | [PNG](diagrams/A-platform-architecture.png) | [Mermaid](mermaid/A-platform-architecture.mmd) · [Draw.io](diagrams/A-platform-architecture.drawio) · [SVG](diagrams/A-platform-architecture.svg) |
| B | [Hub-spoke network](architectures/B-hub-spoke.md) | [PNG](diagrams/B-hub-spoke.png) | [Mermaid](mermaid/B-hub-spoke.mmd) · [Draw.io](diagrams/B-hub-spoke.drawio) · [SVG](diagrams/B-hub-spoke.svg) |
| C | [Identity and access](architectures/C-identity.md) | [PNG](diagrams/C-identity.png) | [Mermaid](mermaid/C-identity.mmd) · [Draw.io](diagrams/C-identity.drawio) · [SVG](diagrams/C-identity.svg) |
| D | [Unity Catalog](architectures/D-unity-catalog.md) | [PNG](diagrams/D-unity-catalog.png) | [Mermaid](mermaid/D-unity-catalog.mmd) · [Draw.io](diagrams/D-unity-catalog.drawio) · [SVG](diagrams/D-unity-catalog.svg) |
| E | [Deployment architecture](architectures/E-deployment.md) | [PNG](diagrams/E-deployment.png) | [Mermaid](mermaid/E-deployment.mmd) · [Draw.io](diagrams/E-deployment.drawio) · [SVG](diagrams/E-deployment.svg) |

## Implementation roadmap

Read in dependency order. Design decisions and network handoff precede workspace provisioning.

| Phase | Guide | Outcome |
|---|---|---|
| 0 | [Roles, ownership and RACI](docs/00-roles-and-ownership.md) | Establish accountable teams and responsibilities |
| 1 | [Reference architecture and flow matrix](docs/01-reference-architecture.md) | Understand network, data and identity paths |
| 2 | [Architect design decisions](docs/02-architect-design-decisions.md) | Workspace topology, capacity, security posture and approval |
| 3 | [Azure foundation — seven steps](docs/azure-foundation.md) | Subscription, VNet, NSG, Private Link, DNS, egress and source connectivity |
| 4 | [Cloud and network handoff](docs/04-network-cloud-handoff.md) | Request pack, subnet requirements, network rules and deliverables |
| 5 | [Platform engineer build](docs/03-platform-engineer-build.md) | Workspace, identity, access connector, ADLS, Unity Catalog and compute governance |
| 6 | [Terraform module and deployment design](terraform/README.md) | Layer contracts, state boundaries, providers and CI/CD gates |
| 7 | [Joint validation](docs/05-joint-validation.md) | Verify connectivity, permissions, isolation and auditability |
| 8 | [Operations after go-live](docs/06-operations.md) | Access, key rotation, capacity, cost and policy maintenance |

## Terraform architecture

![Terraform delivery layers](diagrams/E-deployment.png)

| Layer | Scope |
|---|---|
| 00 — foundation | Resource groups, Key Vault and policy |
| 10 — network | VNet, subnets, firewall routing, endpoints and DNS |
| 20 — workspace | Databricks workspace, Access Connector and storage |
| 30 — account | Metastore assignment, network connectivity configuration and identities |
| 40 — Unity Catalog | Credentials, external locations, catalogs, bindings and grants |
| 50 — workspace config | Compute policies, SQL warehouses, settings and entitlements |

This repository documents the Terraform design and module interfaces; it does **not** yet include deployable Terraform modules or a runnable CI/CD pipeline.

## Repository layout

```text
architectures/    # Five architecture views
docs/             # Role-based build guide, foundation, handoff and validation
docs/source/      # Complete sanitized source transcript
diagrams/         # Azure-icon PNG, SVG and editable Draw.io files
diagrams/icons/   # Azure service icon provenance and assets
mermaid/          # Source Mermaid definitions
scripts/          # Reproducible diagram builder
terraform/        # Layer design, module contracts and release model
```

## Status and source

- [Full sanitized source transcript](docs/source/Azure_Databricks_Workspace_Source_Transcript.md) preserves the source tables, settings, and original Mermaid definitions. A few cropped labels were reconstructed from adjacent text.
- [Official documentation references from the guide](docs/07-references.md) are preserved for subsequent technical verification.
- All organization-specific names and identifiers are removed. Subnet prefix lengths and naming patterns are illustrative; no original screenshots are published.
- Azure architecture icons: [asset provenance](diagrams/icons/README.md). Diagrams are original conceptual reconstructions, not official Azure product diagrams. No live deployment or technical validation has been performed.

To regenerate diagrams locally, install Python 3 and Inkscape, then run `python scripts/build_diagrams.py`.
