# 03 · From installation to a useful answer

**Verdict** — The CLI sample works in a core-only installation. The five-minute goal is plausible for the scripted example. Human setup time, package download, decisions, trust prompts and editor reloads remain unmeasured.

## Reproduce in a new directory

Use the locally built wheel in [the runbook](evidence/README.md) or an equivalent trusted installation. In a disposable shell with a new private home, run the following from an empty directory.

```sh
contextvoyage sample commerce
cd commerce
ctxv init --only orders --only shipping --yes --client none
ctxv doctor
ctxv explore 'Who consumes order.cancelled?' --workspace "$PWD"
ctxv team-review --workspace "$PWD" orders/api.py
```

The guided desktop path starts with `contextvoyage init` and a Teams or Enterprise choice. The installation above avoids changing any editor settings. The installed [first run](evidence/journey-first.json) and [repeat with extra controls](evidence/journey.json) produced the same first citation.

| Step | Run 1, ms | Run 2, ms | What a newcomer learns |
|---|---:|---:|---|
| Generate sample | 1,031 | 1,123 | Four disposable checkouts, two selected in the suggested setup |
| Initialize | 950 | 1,060 | Local searchable source saved, repositories selected |
| Diagnose | 607 | 646 | Five files, three Python source files, no parse errors, wider coverage unknown |
| Ask | 358 | 294 | Shipping subscribes at `shipping/listener.py:1` |
| **Sum** | **2,946** | **3,123** | Includes process startup for these commands |

A reader should be able to explain why Warehouse is missing. When all three source checkouts were indexed the review returned both Shipping and Warehouse.

## Friction and recommended fixes

1. **Scope** — The fixed selection persists. A newly appearing checkout need not be part of a refresh. Present the active selection, whether it is fixed, the expected inventory if supplied, and one scope-change action with the first answer. Keep explicit selection for untrusted parent directories.
2. **Target resolution** — From the initialized root, `doctor` and `review` can operate without the workspace flag. The same Explore request without the flag exited 2 with a database-missing error and a recovery suggestion. Show a copyable scoped command in the error. Do not silently select a same-named workspace or switch away from an explicit database.
3. **Client status** — The CLI diagnosed no matching project entry after an intentional `--client none`. A user may read that as a failed setup. Separate index health, selected integrations and whether the actual client has connected. `connect codex --skill --status` returned a useful correction. The supported status command is `ctxv connect --skill --status`.
4. **Optional dependencies** — The base wheel is sufficient for the Python example. Offer a preflight that separates grammar availability, compiler installation, effective scope, source retention and a real caller check. [Language results](06-language-support.md) show why “parsed” is insufficient.
5. **Exit** — Explain that removing a workspace listing, deleting an index and removing client configuration are separate actions. Link the [workspace retention instructions](../../architecture/SMALL_TEAM.md#change-a-saved-workspace) before indexing real projects.

## Adoption test

Recruit a solo developer, a multi-repository teammate, an agent user, a platform engineer and a security reviewer. Record installation method, elapsed time from homepage, first verified citation, failed commands, permission surprises and support requests. Pass the local guided path when at least four of five find the first correct citation within five minutes and all five identify what the client can read. Then repeat on a real, authorized project with an independently known caller. This participant test remains open.
