"""Choose a deployment before touching a workspace. Enterprise edits use the operator directory."""

import shlex
import sys
from pathlib import Path

from contextvoyage import folders, org_providers
from contextvoyage import organization as org

DEPLOYMENTS = {
    "compose": {
        "label": "Docker Compose (local or VM)",
        "description": "Run a private Commerce trial with PostgreSQL. For a shared server, configure your own identity provider and HTTPS proxy.",
        "guide": "docker-compose-on-a-laptop",
        "steps": (
            "python3 -m pip install '.[identity]'",
            'export CONTEXTVOYAGE_CONFIG="$HOME/.contextvoyage-commerce"',
            "export COMPOSE_FILE=deploy/compose.yaml COMPOSE_PROJECT_NAME=contextvoyage-commerce",
            'python3 -m scripts.compose_setup pilot "$CONTEXTVOYAGE_CONFIG"',
            "docker compose build settings",
            "docker compose up -d --wait",
            'python3 -m scripts.compose_setup publish "$CONTEXTVOYAGE_CONFIG"',
            'python3 -m scripts.compose_setup check "$CONTEXTVOYAGE_CONFIG"',
        ),
    },
    "helm": {
        "label": "Kubernetes (local or cloud)",
        "description": "Use Helm with your own image registry, PostgreSQL, persistent storage and identity provider. Render the chart before installing.",
        "guide": "kubernetes-with-helm",
        "steps": (
            'docker build -f deploy/Dockerfile -t "$IMAGE" .',
            'helm lint deploy/helm/contextvoyage -f "$VALUES"',
            'helm template contextvoyage deploy/helm/contextvoyage -f "$VALUES"',
        ),
    },
}


def deployment_options():
    return {
        target: {
            "label": option["label"],
            "description": option["description"],
            "guide": "https://linson007.github.io/contextvoyage/deployments.html#" + option["guide"],
            "command": f"contextvoyage init --enterprise --deployment {target}",
        }
        for target, option in DEPLOYMENTS.items()
    }


def server_steps(target):
    option = deployment_options()[target]
    print(option["label"])
    print(option["description"])
    print("Run from a matching source checkout in a virtual environment.")
    if target == "helm":
        print("Set IMAGE to your tagged registry image and VALUES to your Helm values file.")
    else:
        print("Use a new private directory and an unused Compose project. Keep the pilot on loopback.")
    print(*DEPLOYMENTS[target]["steps"], sep="\n")
    print("Deployment and migration guide", option["guide"])
    print("No settings changed or services started by this command.")


def options(cmd):
    cmd.description = (
        "Choose Teams or Enterprise on a private setup page in your browser. Use --terminal for the text menu. "
        "Without a choice, --yes, noninteractive input "
        "and workspace options use Teams. The optional root is the Teams project or the trusted "
        "parent of Enterprise Git checkouts."
    )
    mode = cmd.add_mutually_exclusive_group()
    mode.add_argument("--terminal", action="store_true", help="Use the terminal deployment picker")
    mode.add_argument(
        "--web",
        action="store_true",
        help="Start browser setup even with redirected input. Prints a private link.",
    )
    mode.add_argument(
        "--teams", action="store_true", help="Index a local workspace without the deployment picker"
    )
    mode.add_argument(
        "--enterprise", action="store_true", help="Manage an organization, teams and repositories"
    )
    cmd.add_argument("--team-name", help="Display name for the local Teams workspace")
    group = cmd.add_argument_group("Enterprise setup")
    group.add_argument(
        "--deployment",
        choices=("native", *DEPLOYMENTS),
        help="With --enterprise, use native setup (default) or print operator steps for Compose or Helm",
    )
    group.add_argument(
        "--organization",
        type=Path,
        help="Private directory database (default: organization.sqlite under --home)",
    )
    group.add_argument("--name", help="Create a new organization with --enterprise --yes")
    org_providers.options(group)


def quantity(count, singular, plural=None):
    return f"{count} {singular if count == 1 else plural or singular + 's'}"


def use_teams(args):
    """Leave unattended invocations and explicit workspace options on the original path."""
    local = (
        args.workspace is not None
        or args.client
        or args.worktree
        or args.review_tools
        or args.explore
        or args.compact
        or args.all_folders
        or args.team_config
        or getattr(args, "team_name", None) is not None
        or args.only
        or args.exclude
        or args.clear_exclusions
        or args.repos_only
        or args.reconfigure
        or args.parsers is not None
        or args.java_modules is not None
        or args.typescript is not None
        or args.go is not None
        or args.kotlin is not None
        or args.java_group
        or args.parallel is not None
        or args.watch
    )
    if args.deployment and not args.enterprise:
        raise ValueError("Use --enterprise with --deployment.")
    if not args.enterprise and (
        args.organization or args.name is not None or args.integrations or args.checkout_root
    ):
        raise ValueError("Use --enterprise for organization and provider options.")
    if args.enterprise and local:
        raise ValueError(
            "Workspace, parser and assistant options require Teams. Run init --enterprise separately."
        )
    if args.deployment in DEPLOYMENTS:
        if args.root or args.organization or args.name is not None or args.integrations or args.checkout_root:
            raise ValueError("Use native setup for local directory and provider options.")
        server_steps(args.deployment)
        return False
    interactive = not args.yes and sys.stdin.isatty()
    if args.web and (local or args.yes):
        raise ValueError("Use --web without --yes or Teams workspace options.")
    if args.terminal and not interactive:
        raise ValueError("Use --terminal with an interactive terminal and without --yes.")
    try:
        if not args.enterprise:
            if args.teams or local or (not interactive and not args.web):
                return True
            if args.web or (not args.terminal and sys.stdout.isatty()):
                from contextvoyage import web_setup

                if web_setup.start(args):
                    return False
                print("Browser setup unavailable. Continuing in the terminal.", file=sys.stderr)
            choice = folders.pick_one(
                "ContextVoyage · Choose a deployment",
                {
                    "teams": "Teams       Index local checkouts and connect a coding agent",
                    "enterprise": "Enterprise  This computer, native setup",
                    **{key: "Enterprise  " + value["label"] for key, value in DEPLOYMENTS.items()},
                },
            )
            if choice in DEPLOYMENTS:
                server_steps(choice)
                return False
            if choice != "enterprise":
                return choice == "teams"
        enterprise(args, interactive)
    except (EOFError, KeyboardInterrupt):
        print("\nSetup stopped. Completed changes are saved.")
    return False


def enterprise(args, interactive):
    if args.root and (args.checkout_root or args.integrations):
        raise ValueError("Choose a checkout parent or a provider option, not both.")
    if not interactive and (not args.yes or args.name is None):
        raise ValueError(
            "Use a terminal to manage Enterprise or --enterprise --yes --name NAME to create it."
        )
    if interactive and args.name is not None:
        raise ValueError("Use --name with --enterprise --yes to create a new organization.")
    if not interactive and (args.root or args.checkout_root or args.integrations):
        raise ValueError(
            "Unattended setup only creates an organization. Use org import to register repositories."
        )

    path = (args.organization or args.home / org.DEFAULT_FILENAME).expanduser().absolute()
    print(f"Enterprise directory · {path}")
    exists = path.exists()
    if exists and not interactive:
        raise ValueError("Organization path already exists. Use interactive setup to manage it.")
    version, config = 0, None
    if exists:
        with org.store(path) as db:
            version, config = org.settings(db)
    if not config:
        name = args.name
        if interactive:
            name = input("Organization name (blank to cancel): ").strip()
            if not name:
                return
        if not args.organization:
            from contextvoyage.org_worker import private_dir

            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            private_dir(path.parent)
        with org.store(path, create=not exists, write=True) as db:
            org.mutate(db, "configure", {"name": name}, expected=version)
        print("Created organization", name)
    editor = Directory(path, args.checkout_root or args.root, args.integrations)
    if interactive:
        editor.run()
    editor.next_steps()


class Directory:
    """Reload between actions. No write lock is held while waiting for a human or a provider."""

    def __init__(self, path, root, integrations):
        self.path = path
        self.root = root
        self.integrations = integrations
        self.team = None
        self.message = "Each completed change is saved immediately."
        with org.store(path) as db:
            self.installation = org.installation(db)

    def reload(self):
        with org.store(self.path) as db:
            if org.installation(db) != self.installation:
                raise ValueError("The organization changed. Restart setup.")
            self.version, settings = org.settings(db)
            self.name = settings["name"]
            self.teams = org.teams(db)
            self.repos = org.repositories(db)
            self.jobs = dict(db.execute("SELECT name,phase FROM queue"))
        if self.team not in self.teams:
            self.team = None

    def save(self, action, **data):
        with org.store(self.path, write=True) as db:
            if org.installation(db) != self.installation:
                raise ValueError("The organization changed. Restart setup.")
            result = org.mutate(db, action, data, expected=self.version)
        targets = result["changed"]
        verb = "Deleted" if action in ("remove_team", "remove_repository") else "Saved"
        self.message = verb + " · " + (targets[0] if len(targets) == 1 else f"{len(targets)} repositories")

    def run(self):
        while True:
            self.reload()
            try:
                if self.team is None:
                    if not self.overview():
                        return
                else:
                    self.team_screen()
            except (ValueError, OSError) as exc:
                self.message = str(exc)

    def overview(self):
        counts = dict.fromkeys(self.teams, 0)
        for repo in self.repos.values():
            for key in [repo["primary"], *repo["contributors"]]:
                if key:
                    counts[key] += 1
        choices = {"+": "Add team"}
        for key, team in self.teams.items():
            choices[key] = f"{team['name']} ({key}) · {quantity(counts[key], 'repo')}"
        if self.repos:
            choices["*"] = f"All repositories ({len(self.repos)}) · includes unassigned"
        choices["-"] = "Finish setup"
        key = folders.pick_one(f"Enterprise · {self.name} · Teams", choices, notes=(self.message,))
        if key in (None, "-"):
            return False
        if key == "+":
            key = input("New team ID, e.g. shop/orders (blank to cancel): ").strip()
            if key:
                org.identifier(key)
                if key in self.teams:
                    raise ValueError("Team already exists. Choose it to edit its name.")
                name = input(f"Display name [{key}]: ").strip() or key
                self.save("teams", teams=[{"id": key, "name": name}])
                self.team = key
        elif key == "*":
            name = folders.pick_one(
                "All repositories",
                {n: f"{n} · {r['primary'] or 'Unassigned'}" for n, r in self.repos.items()},
            )
            if name:
                self.repository(name)
        else:
            self.team = key
        return True

    def team_screen(self):
        key = self.team
        team = self.teams[key]
        choices = {"+": "Add repositories"}
        for name, repo in self.repos.items():
            if repo["primary"] == key or key in repo["contributors"]:
                role = "Primary" if repo["primary"] == key else "Contributor"
                choices[name] = f"{name} · {role} · {self.jobs.get(name, 'CI')}"
        notes = [self.message]
        if len(choices) > 1:
            notes.append("Select a repository to edit its teams or remove it.")
        choices.update({"~": "Edit team name", "!": "Delete team", "-": "Back to teams"})
        choice = folders.pick_one(f"{self.name} · {team['name']} ({key})", choices, notes=notes)
        if choice in (None, "-"):
            self.team = None
        elif choice == "+":
            self.add_repositories()
        elif choice == "~":
            name = input(f"New display name for {key} (blank to cancel): ").strip()
            if name:
                self.save("teams", teams=[{"id": key, "name": name}])
        elif choice == "!":
            for name, repo in self.repos.items():
                if key in (repo["primary"], *repo["contributors"], *repo["access"], *repo["paths"].values()):
                    raise ValueError(f"Clear ownership, path or access references on {name} first.")
            if self.confirm_delete("team", key):
                self.save("remove_team", id=key)
                self.team = None
        else:
            self.repository(choice)

    def add_repositories(self):
        choices = {
            "new": "Discover Git repositories" if self.integrations else "Select local Git checkouts",
            "ci": "Register a CI repository by name",
        }
        existing = {
            name: f"{name} · {r['primary'] or 'Unassigned'}"
            for name, r in self.repos.items()
            if self.team != r["primary"] and self.team not in r["contributors"]
        }
        if existing:
            choices["existing"] = "Link a registered repository"
        choice = folders.pick_one(f"Add repositories to {self.team}", choices)
        if choice == "ci":
            name = input("CI repository name (blank to cancel): ").strip()
            if name:
                if name in self.repos:
                    raise ValueError("Already registered. Edit this repository or link it to the team.")
                self.save("repositories", repositories=[{"name": name, "primary": self.team}])
        elif choice == "existing":
            name = folders.pick_one(
                "Choose a repository",
                existing,
                notes=("Join as a contributor, or become primary if the repository is unassigned.",),
            )
            if name:
                row = self.repos[name]
                edit = (
                    {"contributors": [*row["contributors"], self.team]}
                    if row["primary"]
                    else {"primary": self.team}
                )
                self.save("repositories", repositories=[dict(name=name, **edit)])
        elif choice == "new":
            self.discover()

    def discover(self):
        source = self.integrations
        if source:
            providers = org_providers.configuration(source)["providers"]
            if not providers:
                raise ValueError("No Git providers configured.")
            provider = folders.pick_one("Choose a Git provider", {p: p for p in providers})
            if provider is None:
                return
        else:
            root = self.root or input("Trusted parent of Git checkouts (blank to cancel): ").strip()
            if not root:
                return
            source = org_providers.CheckoutRoot(Path(root).expanduser().resolve(strict=True))
            provider = "local"
        rows = org_providers.discover(source, provider, "repositories")
        registered = {(r["provider"], r["project"]) for r in self.repos.values()}
        available = {
            r["project"]: r
            for r in rows
            if r["name"] not in self.repos and (provider, r["project"]) not in registered
        }
        if not available:
            raise ValueError(
                "No new repositories found. Link an existing registration or check the provider."
            )
        selected = folders.pick(
            {p: p if p == r["name"] else f"{p}  ({r['name']})" for p, r in available.items()},
            set(),
            title=f"Add to {self.team} · {provider}",
            optional=True,
            notes=("Selected repositories will queue for Git indexing.",),
        )
        if selected:
            self.save(
                "repositories", repositories=[dict(available[p], primary=self.team) for p in sorted(selected)]
            )
            if not self.integrations:
                self.root = source.root

    def repository(self, name):
        row = self.repos[name]
        owner, others = row["primary"], row["contributors"]
        choices = {"primary": "Edit primary team", "contributors": "Edit contributing teams"}
        if name in self.jobs:
            choices["enabled"] = "Pause indexing" if row["enabled"] else "Resume indexing"
        if self.team:
            choices["unlink"] = f"Remove from {self.team}"
        choices["delete"] = "Delete registration for all teams"
        source = (
            f"{row['provider']}/{row['project']} · {self.jobs.get(name, 'external')}"
            if row["provider"]
            else "CI"
        )
        choice = folders.pick_one(
            f"Edit repository · {name}",
            choices,
            notes=(
                f"Source: {source}",
                f"Primary: {owner or 'Unassigned'}",
                f"Contributors: {', '.join(others) or 'None'}",
                f"Path overrides: {len(row['paths'])} · Access teams: {len(row['access'])}",
            ),
        )
        if not choice:
            return
        if choice == "delete":
            print(f"Delete {name} from the directory for ALL teams, including its job and access list.")
            print(
                "Git files, cached data, publications and gateway grants remain. Review withdrawal separately."
            )
            if self.confirm_delete("registration", name):
                self.save("remove_repository", name=name)
            return
        labels = {key: f"{t['name']} ({key})" for key, t in self.teams.items()}
        if choice == "primary":
            labels["-"] = "Unassigned"
            current = owner or "-"
            key = folders.pick_one(
                f"Primary team for {name}",
                {
                    current: labels[current] + " (current)",
                    **{k: v for k, v in labels.items() if k != current},
                },
            )
            if key is None or key == current:
                return
            edit = {"primary": None if key == "-" else key, "contributors": [t for t in others if t != key]}
        elif choice == "contributors":
            labels.pop(owner, None)
            if not labels:
                raise ValueError("Add another team before choosing contributors.")
            selected = folders.pick(
                labels,
                set(others),
                title=f"Contributors to {name}",
                optional=True,
                notes=("Use N to clear contributors. Skip keeps current contributors.",),
            )
            if selected == set(others):
                return
            if input(
                f"Save contributors for {name}: {', '.join(sorted(selected)) or 'none'}? [y/N] "
            ).strip().lower() not in ("y", "yes"):
                return
            edit = {"contributors": sorted(selected)}
        elif choice == "unlink":
            if input(
                f"Remove {self.team} ownership of {name}? Keep access and path rules. [y/N] "
            ).strip().lower() not in ("y", "yes"):
                return
            edit = (
                {"primary": None}
                if self.team == owner
                else {"contributors": [t for t in others if t != self.team]}
            )
        else:
            edit = {"enabled": not row["enabled"]}
        self.save("repositories", repositories=[dict(name=name, **edit)])

    def confirm_delete(self, kind, key):
        if input(f"Type {key} to delete this {kind}: ").strip() == key:
            return True
        self.message = "Deletion cancelled."
        return False

    def next_steps(self):
        self.reload()
        state = shlex.quote(str(self.path))
        teams = quantity(len(self.teams), "team")
        repos = quantity(len(self.repos), "repository", "repositories")
        print(f"{self.name} · {teams} · {repos}")
        print(f"  contextvoyage init --enterprise --organization {state}")
        print(f"  contextvoyage org --state {state} show")
        print("Open the local directory, adding --graph PATH for a synchronized hub")
        print(f"  contextvoyage web --organization {state}")
        if self.jobs:
            if self.integrations:
                provider = "--integrations " + shlex.quote(str(self.integrations.absolute()))
            elif self.root and all(self.repos[n]["provider"] == "local" for n in self.jobs):
                provider = "--checkout-root " + shlex.quote(str(self.root.expanduser().resolve()))
            else:
                print("Use the original checkout parent or provider file to run the Git worker.")
                return
            print("To process queued Git jobs with the approved sources, run")
            print(f"  contextvoyage org --state {state} {provider} worker")
