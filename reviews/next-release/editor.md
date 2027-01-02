# Try the editor workflow

[Measured outcomes](agent-results.md) · [Supported Python API](../../architecture/AGENT_CONTEXT.md#withhold-a-decision-without-asking-a-model) · [Reference callback](selector.py) · [Rehearsal](try_editor.py)

**Experimental callback.** In the [paired comparison](agent-results.md#choosing-scope-before-showing-paths), the model missed all 60 subset requests. Keep the example for integration testing. Require explicit confirmation of every line and use direct file choices where possible.

Use the review helper when a developer already knows the relationship and target. For example, a developer changing `order.cancelled` might want to review only the Shipping subscriber. The installed `review_sites` helper obtains the authorized evidence, omits protected paths and checks the result again. The optional callback in this directory shows how a host can ask which lines to propose for inspection. It has no write operation.

## Run without a model

Use Python 3.13, Git 2.28 or newer and a checkout of this release. The following commands create a separate environment and run the [Commerce rehearsal](try_editor.py) with the installed package.

```sh
lab=$(mktemp -d)
python3 -m venv "$lab/venv"
"$lab/venv/bin/python" -m pip install 'contextvoyage==1.1.88'
"$lab/venv/bin/python" -I reviews/next-release/try_editor.py
```

The rehearsal creates a temporary Commerce workspace with a private home and no agent setup. The scripted decisions demonstrate the interface. They say nothing about how often a model makes a correct choice.

| Developer request or event | What the host returned on the installed candidate |
|---|---|
| Review all eligible subscribers | The first lines of `shipping/listener.py` and `warehouse/release.py` |
| Review Shipping only | The Shipping line |
| Review every subscriber except Shipping | The Warehouse line |
| Identify the subscriber that ran at noon | Abstention. A static link has no execution time. |
| Review all eligible subscribers with Warehouse protected | The Shipping line |
| Both subscribers protected | No choices and no model call |
| An edit between the choice and the second read | The second read withheld the stale source. The host rejected the selection. |

Both the core and language-enabled installations performed 12 reads for these seven cases. No read returned a source snippet. An early rehearsal assertion expected the source status `omitted` even on the last read. The CLI correctly reported `withheld_stale`. The rehearsal now checks for that distinction and verifies that the stale menu is empty.

## Review explicit files locally

A developer can supply a narrow scope without sending paths to a model. Keep [`path_review.py`](path_review.py) with your client. This is example code in the repository. The installed library provides `review_sites` and `EditScope`. Nothing here changes an agent's default setup.

Use one short scope sentence. Names are case-sensitive and paths start at the workspace root.

| Scope for the two Commerce subscribers | Proposed evidence |
|---|---|
| `Review all matches.` | Shipping and Warehouse |
| `Only shipping/listener.py.` | Shipping, line 1 |
| `Only listener and release.` | Both matching file stems |
| `Every file except shipping/.` | Warehouse, line 1 |
| `Only shipping/ and unknown/.` | Abstain because one path is unknown |
| `Every job except listener. Only release.` | Abstain because the directions conflict |

A stem, basename or folder component must resolve to one eligible file. A full folder ending in `/` can match several. A chosen file contributes every returned line in that file. Use explicit row IDs when only one line should change. A missing or ambiguous name, an empty choice or a stale snapshot cannot authorize a broader choice.

The following function runs against an initialized Commerce workspace with Orders, Shipping and Warehouse. Supply a trusted absolute path to the installed `ctxv` and a function returning the current nonempty protected list. With `orders/` protected, the example returns `warehouse/release.py:1`.

```python
import json
import subprocess

from contextvoyage.explore_session import EditScope
from contextvoyage.site_review import review_sites
from path_review import explicit_choices


def match_subscribers(ctxv, workspace, protected_paths, instruction="Every file except shipping/."):
    def read():
        output = subprocess.check_output(
            [
                ctxv,
                "explore",
                "order.cancelled",
                "--sites",
                "consumers",
                "--workspace",
                workspace,
                "--source",
                "none",
                "--max_bytes",
                "16384",
                "--limit",
                "8",
            ],
            text=True,
            timeout=60,
        )
        return json.loads(output)

    return review_sites(
        read,
        explicit_choices(instruction),
        scope=lambda: EditScope(tuple(protected_paths())),
    )
```

Keep this scope separate from free-form tickets. The example recognizes a small set of sentences such as `Only …`, `All files` and `Every match except …`. It does not understand arbitrary English, nested exceptions, wildcard paths or implied references. Show every proposed file to the developer. Support for declines and rechecking evidence does not prevent a misinterpreted request.

The optional `requested_value(request, role, ask)` asks a host-supplied model to quote a replacement from two short values in backticks. For example, use “Change \`order.cancelled\` to \`order.cancelled.v2\` for subscriptions. Only shipping/.” It sends the developer's text and role, including any names within the text, to the chosen provider. It sends no retrieved source. Keep this step disabled without approval for that disclosure. A model can choose the wrong literal. Display the quote for inspection and never execute it or use it to authorize a change.

Run `"$lab/venv/bin/python" -I reviews/next-release/test_path_review.py` to check the [local examples](test_path_review.py). See the [explicit path study](agent-results.md#explicit-path-matching) for the paired results and the limits of the test.

## Connect a model selector

Keep [`selector.py`](selector.py) with your editor integration. This file is supplied with the review. The following function expects your host's model callback and a local Commerce workspace initialized with Orders, Shipping and Warehouse. The executable and workspace path come from trusted settings. The host checks file access and edit policy separately.

```python
import json
import subprocess

from contextvoyage.explore_session import EditScope
from contextvoyage.site_review import review_sites
from selector import scoped_selector


def check_subscribers(ctxv, workspace, ask, protected_paths):
    def read():
        raw = subprocess.check_output(
            [
                ctxv,
                "explore",
                "order.cancelled",
                "--workspace",
                workspace,
                "--sites",
                "consumers",
                "--limit",
                "8",
                "--max_bytes",
                "16384",
                "--source",
                "none",
            ],
            text=True,
            timeout=60,
        )
        return json.loads(raw)

    def policy():
        return EditScope(tuple(protected_paths()))

    select = scoped_selector("Review the Shipping subscriber only.", ask)
    return review_sites(read, select, scope=policy)
```

- `protected_paths()` must return the current, nonempty list of exact indexed files or folders. Omit the `scope` argument when there is no protection policy. A protected path can still be readable. Never use this filter to authorize access.
- `ask(instructions, data, schema)` is a host-supplied function returning a JSON object. A model call is optional. The first request includes the developer's instruction and the relationship type. Treat the instruction as potentially sensitive. The host must approve the model provider, retention policy and disclosure of any path names. Do not give the model a shell or file access for this step.
- The first answer selects `all`, `only`, `except` or `unavailable`. Only the middle two options send a second request with eligible row IDs, locations and test hints. For `except`, name the rows to omit. If the model supplies no rows, the callback abstains. A wrong exclusion can still return too many rows. Show the proposed list to the developer.
- A positive choice always requires another authorized read. A changed scope, invalid response, timeout or changed evidence must end that selection. Ask for a fresh review. If the menu is empty, check the scope and index freshness before inferring anything about missing consumers.
- If the editor already has exact paths, prefer a direct local filter. A model cannot tell which checkout or release a developer intended, establish that a live system executed a path or authorize a write. Confirm the current file bytes and user permissions immediately before any edit.

The [nine local regression tests](test_selector.py) run with `python3 -IS reviews/next-release/test_selector.py` from a checkout. They include out-of-range IDs, duplicate IDs, added fields, a changed file and a changed edit policy.
