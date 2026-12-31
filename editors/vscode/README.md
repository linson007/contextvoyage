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
