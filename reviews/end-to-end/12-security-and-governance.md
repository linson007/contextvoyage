# 12 · Access, privacy and governance

**Scope** — This is a defensive review of documented controls, source structure and existing functional tests. It does not certify a deployment, independently assess a customer's policy or replace a specialist security assessment. No production account or private repository was queried.

## Trust boundaries

| Boundary | Observed design and checks | Required operator action |
|---|---|---|
| Local filesystem | Managed Teams setup retains searchable source. Standalone retention is optional. Filesystem mode can include eligible uncommitted files regardless of Git ignore rules. [Storage guidance](../../SECURITY.md#what-stays-on-disk) | Use explicit roots and exclusions. Inspect covered files before connecting an agent. Review copies, reports, checkpoints and backups when reducing scope. |
| Local client | A project CLI skill runs as the local shell account. An MCP profile narrows advertised functions. [Client rules](../../GATEWAY.md) | Give gateway-only users the approved relay, without equivalent filesystem or raw SQLite access. Document whether a client sends context to a model provider. |
| Shared reads | Unix identities, optional signed subjects, HTTP resource policies, tool and folder grants. [Access tests](../../tests/test_gateway.py) and [identity tests](../../tests/test_identity.py) | Test representative allowed and denied reads, including source retrieval independently from graph access. Repeat after policy change and on each replica. |
| Publication | [Transfer tests](../../tests/test_enterprise_transfer.py) and the [synthetic replay](evidence/shared.json) verify approved HEADs, source exclusion in the tested local publication path and restored published evidence. | Separate worker, publisher and query credentials. Treat names, owners, paths and edge facts as sensitive even without source. Inspect publication age and failed jobs. |
| Directory and portal | [Organization tests](../../tests/test_org_access.py) cover scoped roles, revocation and audit rollback. [Portal guide](../../architecture/ENTERPRISE.md#administer-a-shared-review) distinguishes voting from reading. | Identify who can register, publish, read and approve. Require evidence and retain the decision against its exact publication. |
| Exports and offline use | A downloaded baseline contains approved pins. An installation transfer can contain directory history and release evidence. | Set custody, encryption, retention and disposal policy. Revocation on the next online call does not retract a previously copied artifact. |
| Generated site | Commerce is synthetic. Local-only actions are excluded. Browser checks enforce sample restrictions and navigation parity. | Keep all real customer data and local paths out of tracked examples. Review generated artifacts on deployment. |

## Release criteria for a shared pilot

- Run the same authorized query with two different reader scopes. Verify each result against a separately approved expected set. Avoid disclosing excluded identities, file paths or counts in “missing” status. Keep audit outputs private.
- Treat source, tool text, tickets and logs as untrusted data. Require an explicit decision before running commands obtained from retrieved evidence. The [supplied skill](../../contextvoyage/skills/contextvoyage/SKILL.md) already gives this instruction.
- Require identity rotation, access revocation, old-snapshot handling, unavailable audit storage and degraded publication rehearsals. Existing test success covers specific fixtures. For the [repeated load trial](10-team-and-enterprise-fit.md), all 275 expected denials reconciled with the synthetic audit totals.
- Keep the dashboard on a private trusted endpoint and keep the gateway separate. Validate protected transport, issuer, audience and policy in the deployment environment using [the operator guide](../../GATEWAY.md#streamable-http).
- For an emergency scope reduction, stop use of affected exports, invalidate caches, reissue scoped evidence and follow the organization's retention process. Rebuild private indexes where the retained data boundary changed. Never promise that refreshing deletes every copy.

**Outstanding evidence** — No customer identity provider, managed key service, corporate backup system, multi-region network or real staff access process was tested. No claim is made about regulatory compliance. The highest-priority new design review is the data boundary around the [proposed hybrid comparison](11-hybrid-indexing.md).
