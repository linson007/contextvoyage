# ContextVoyage for Visual Studio Code

**Install from source · Local folders only.** Dashboard links can open an editor without this extension. Use the development host below for review commands.

Run a private CLI review from a trusted local VS Code workspace. This development extension requires VS Code 1.85 or later, Git and an installed ContextVoyage CLI.

## Run a review in VS Code

1. [Install ContextVoyage](../../GUIDE.md#install-it-yourself). Run `contextvoyage init --client none` at the project root and verify the result with `contextvoyage doctor`. Use the exact indexed folder in VS Code. The commands work without an MCP client.
2. From the ContextVoyage source checkout, open the indexed folder in the extension development host.

   ```sh
   code --extensionDevelopmentPath="$PWD/editors/vscode" /path/to/indexed-folder
   ```

3. If the CLI is outside the editor's PATH, set `contextvoyage.executable` to its absolute path in user settings.
4. Save a file and run **ContextVoyage: Review Active File**, or run **ContextVoyage: Review Staged Changes** from the Command Palette. For staged changes in a multi-root window, choose a registered workspace.
5. Inspect the **ContextVoyage** output channel. Check the selected files, warnings, owners and tests before sharing any output.
6. From a saved local file, run **ContextVoyage: Open Review Citation** and pick a current external caller. The extension checks the file digest against the citation and selects its line in the editor. A missing file, symlink, unsaved buffer or changed digest requires a fresh review. The output channel now shows the current scope, limitations and candidate sites, including when the list is empty. Run **Review Active File** again for previous callers, owners and tests. For a removed contract, inspect them before assuming the change has no effect.

## Find a caller or subscriber

With the current CLI installed, highlight a symbol, a literal event name or a qualified column in a saved local file. Run **ContextVoyage: Find Relationship Sites**, choose the role, confirm the target and pick a line. In Commerce, select `order.cancelled` and **Subscribers**, then open `shipping/listener.py:1`. A caller can also be identified by a declaration such as `orders/api.py:2`. The CLI receives the target as a literal process argument, so keep sensitive values out of it.

The picker requests [exact relationship lines](../../architecture/AGENT_CONTEXT.md#check-exact-relationship-lines) with source snippets disabled. It requires checked citations and reruns the lookup against the same generation before opening a result. A different scope, claim, limitation or digest cancels the selection. Only the analysis timestamp can change. A possible test is a hint. For an empty list, check scope, coverage and any needed next step in Output. Resolve an ambiguous target or refresh the workspace before retrying. A new or unsupported caller can still be missing.

## Try two repositories

Use Git 2.28+ and a new directory name in a trusted folder.

```sh
contextvoyage sample commerce
cd commerce
contextvoyage init --only orders --only shipping --yes --client none
contextvoyage doctor
contextvoyage team-review --workspace "$PWD" orders/api.py
```

Open the indexed `commerce` folder in the extension development host. Select `orders/api.py` and run **ContextVoyage: Review Active File**. Check the `order.cancelled` subscription at `shipping/listener.py:1`. The workspace includes only Orders and Shipping, so a count of one leaves wider coverage unknown. Check the selected repositories, supported source and last refresh in the draft. Use **Team workspace → Add repositories** in `contextvoyage web` to include Warehouse and repeat.

To check the same file outside the editor, run `contextvoyage review --file orders/api.py` from the indexed workspace. Compare the Shipping citation in the terminal with the output channel. The extension runs the CLI. [Agent setup](https://linson007.github.io/contextvoyage/setup.html) is a separate choice.

This example needs no compiler. Check [optional compiler requirements](../../architecture/COMPILER.md) for Java, TypeScript and Go. The private SQLite index stores searchable source. A connected agent has read access to the entire selection.

## Check the same change in the terminal

From the indexed Git root, replace `src/pricing.py` with a saved path. The first command selects one working file and the second selects the staged changes.

```sh
contextvoyage review --workspace "$PWD" --mode compare --explain --file=src/pricing.py
contextvoyage review --workspace "$PWD" --mode compare --explain --staged
```

Both commands use [Git comparison](../../architecture/SMALL_TEAM.md#review-git-edits) with the local folder as the saved workspace. They read saved files or the Git staging area. They do not refresh the index, run tests or post results. Refresh separately when other files change. Output is private and limited to 8 MiB and two minutes. Use the CLI for larger reviews. Remote and virtual folders are unsupported. This source extension has no Marketplace release.

The private dashboard’s **Open in VS Code** and **Open in Cursor** links use installed URL handlers independently of this extension. Verify the path before opening a file.

From the checkout, run `node --test editors/vscode/extension.test.js` to check argument handling.

For the real host check use the installed CLI and VS Code in an isolated, disposable environment. Run these commands from the source checkout. The host activates the extension and reviews a saved file. The test supplies the folder and citation picker choices. It checks the Shipping selection, unsaved editor contents, stale digest, folder boundary, a staged rename with different contents on disk and the missing executable message. Run in a desktop session with an available display. A stalled document load, display or review reports its step. Confirm that the editor can open `orders/api.py` in the sample before troubleshooting a CLI timeout.

```sh
(
  set -e
  work=$(mktemp -d)
  work=$(cd "$work" && pwd -P)
  export HOME="$work/home" XDG_CONFIG_HOME="$work/config"
  mkdir -p "$HOME" "$work/other" "$work/data/User" "$work/extensions"
  contextvoyage sample "$work/my shop"
  contextvoyage init "$work/my shop" --only orders --only shipping --yes --client none
  orders="$work/my shop/orders"
  git -C "$orders" show HEAD:api.py | sed 's/order.cancelled/order.staged/' > "$orders/api.py"
  git -C "$orders" add -- api.py
  git -C "$orders" show HEAD:api.py > "$orders/api.py"
  echo '{"folders":[{"path":"other"},{"path":"my shop"}]}' > "$work/check.code-workspace"
  python3 -c 'import json, shutil; print(json.dumps({"contextvoyage.executable": shutil.which("contextvoyage")}))' > "$work/data/User/settings.json"
  code --wait --disable-extensions --skip-welcome --disable-telemetry --use-inmemory-secretstorage \
    --user-data-dir="$work/data" --extensions-dir="$work/extensions" \
    --extensionDevelopmentPath="$PWD/editors/vscode" \
    --extensionTestsPath="$PWD/editors/vscode/extension.host.cjs" "$work/check.code-workspace"
  grep -F "ContextVoyage host verified" "$work"/data/logs/*/window*/renderer.log
)
```

Trust only the disposable sample if prompted. The launcher can finish without printing the result. The final line looks for the host confirmation in the isolated renderer log. Check for `shipping/listener.py:1` and the staged result. Close the test window after the check and discard the temporary directory.
