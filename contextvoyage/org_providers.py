"""Read-only provider discovery. Trust only the operator's file for origins and credentials."""

import http.client
import json
import os
import re
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit

from contextvoyage import gateway, hub, json_util
from contextvoyage import organization as org

PAGE_SIZE = 100
MAX_PAGES = 100
MAX_PAGE_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class CheckoutRoot:
    """A local provider approved by the operator, never constructed from a web request."""

    root: Path

    def projects(self):
        from contextvoyage.folders import children

        try:
            root = self.root.resolve(strict=True)
        except RuntimeError as exc:
            raise ValueError("Check the trusted checkout parent") from exc
        if root != self.root or not root.is_dir() or root == root.parent or (root / ".git").exists():
            raise ValueError("Use a trusted parent folder of Git checkouts for --checkout-root")
        return {
            name: (root / name).as_uri()
            for name, repo in children(root).items()
            if repo and hub.REPOSITORY.fullmatch(name) and not (root / name / ".git").is_symlink()
        }


def options(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--integrations", type=Path, help="Operator-approved Git providers")
    group.add_argument(
        "--checkout-root", type=Path, help="Offer immediate Git checkouts as the local provider"
    )


def private(path, size):
    gateway.check_file(path.lstat(), private=True)
    with path.open("rb") as stream:
        gateway.check_file(os.fstat(stream.fileno()), private=True)
        data = stream.read(size + 1)
    if len(data) > size:
        raise ValueError("Provider file exceeds its size limit")
    return data


def origin(value):
    if not isinstance(value, str) or not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]+)?", value):
        raise ValueError("Provide an HTTPS origin without a trailing slash")
    return value


def configuration(path):
    if isinstance(path, CheckoutRoot):
        return {"providers": {"local": {"kind": "catalog", "repositories": path.projects()}}}
    if not path:
        raise ValueError("Supply --integrations with an operator-approved provider file")
    data = json.loads(private(path, MAX_PAGE_BYTES), object_pairs_hook=json_util.unique)
    org.fields(data, ["providers"], ["publish"])
    if not isinstance(data["providers"], dict):
        raise ValueError("Expected named Git providers")
    for key, entry in data["providers"].items():
        org.identifier(key, org.PROVIDER)
        if not isinstance(entry, dict):
            raise ValueError("Check provider settings")
        kind = entry.get("kind")
        if kind == "catalog":
            org.fields(entry, ["kind", "repositories"], ["teams"])
            if not isinstance(entry["repositories"], dict) or not isinstance(entry.get("teams", {}), dict):
                raise ValueError("Expected catalog mappings")
        elif kind in ("github", "gitlab"):
            org.fields(entry, ["kind", "namespace"], ["token_file", "origin"])
            if "origin" in entry:
                origin(entry["origin"])
            if "token_file" in entry and (
                not isinstance(entry["token_file"], str) or not entry["token_file"]
            ):
                raise ValueError("Check the provider token path")
            if kind == "github" and "/" in org.identifier(entry["namespace"]):
                raise ValueError("Use a single GitHub organization")
            org.identifier(entry["namespace"])
        else:
            raise ValueError("Choose github, gitlab or catalog")
    if "publish" in data:
        org.fields(data["publish"], ["url", "keys"])
        if not isinstance(data["publish"]["keys"], dict):
            raise ValueError("Configure each publisher separately")
        if not isinstance(data["publish"]["url"], str):
            raise ValueError("Check the publication endpoint")
        url = urlsplit(data["publish"]["url"])
        origin(url.scheme + "://" + url.netloc)
        if url.query or url.fragment:
            raise ValueError("Check the publication endpoint")
    return data


def request(host, path, headers):
    """Do not forward tokens to redirects, API pagination links or clone URLs."""
    try:
        with closing(http.client.HTTPSConnection(host, timeout=15)) as client:
            client.request("GET", path, headers=headers)
            response = client.getresponse()
            if response.status != 200:
                raise ValueError(f"Provider returned HTTP {response.status}")
            raw = response.read(MAX_PAGE_BYTES + 1)
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError("Cannot reach the configured Git provider") from exc
    if len(raw) > MAX_PAGE_BYTES:
        raise ValueError("Provider page exceeds 8 MiB")
    result = json.loads(raw, object_pairs_hook=json_util.unique)
    if (
        not isinstance(result, list)
        or len(result) > PAGE_SIZE
        or not all(isinstance(row, dict) for row in result)
    ):
        raise ValueError("Unexpected provider response")
    return result


def remote_rows(provider, kind):
    github = provider["kind"] == "github"
    namespace = provider["namespace"]
    headers = {"User-Agent": "ContextVoyage", "Accept": "application/json"}
    if "token_file" in provider:
        token = private(Path(provider["token_file"]), 16384).decode("ascii").strip()
        if not token or any(not 33 <= ord(c) <= 126 for c in token):
            raise ValueError("Check the provider token")
        if github:
            headers["Authorization"] = "Bearer " + token
        else:
            headers["PRIVATE-TOKEN"] = token
    if github:
        host = provider.get("origin", "https://api.github.com")
        prefix = "/api/v3" if "origin" in provider else ""
        route = "teams" if kind == "teams" else "repos"
        path = f"{prefix}/orgs/{namespace}/{route}?"
    else:
        host = provider.get("origin", "https://gitlab.com")
        route = (
            "descendant_groups?" if kind == "teams" else "projects?include_subgroups=true&with_shared=false&"
        )
        path = f"/api/v4/groups/{quote(namespace, safe='')}/{route}"
    for page in range(1, MAX_PAGES + 1):
        batch = request(urlsplit(host).netloc, f"{path}per_page={PAGE_SIZE}&page={page}", headers)
        for row in batch:
            if kind == "teams":
                team = (
                    namespace + "/" + org.identifier(row.get("slug"))
                    if github
                    else org.identifier(row.get("full_path"))
                )
                if team.startswith(namespace + "/"):
                    yield org.identifier(team), org.label(row.get("name"))
            elif not row.get("archived") and not row.get("disabled"):
                full = row.get("full_name" if github else "path_with_namespace")
                if not isinstance(full, str):
                    raise ValueError("Expected a repository path from the provider")
                parent = full[: len(namespace) + 1]
                if parent.casefold() == (namespace + "/").casefold():
                    project = org.identifier(full[len(parent) :])
                    yield project, project.replace("/", "--")
        if len(batch) < PAGE_SIZE:
            return
    raise ValueError("Discovery reached 100 pages. Narrow the namespace or use a reviewed catalog")


def discover(path, name, kind):
    providers = configuration(path)["providers"]
    if name not in providers or kind not in ("teams", "repositories"):
        raise ValueError("Choose a configured provider and inventory type")
    provider = providers[name]
    if provider["kind"] == "catalog":
        entries = provider.get(kind, {})
        rows = entries.items() if kind == "teams" else ((p, p.replace("/", "--")) for p in entries)
    else:
        rows = remote_rows(provider, kind)
    selected = {}
    for key, title in rows:
        if kind == "teams":
            value = dict(id=org.identifier(key), name=org.label(title))
        else:
            value = dict(
                name=org.identifier(title, hub.REPOSITORY), provider=name, project=org.identifier(key)
            )
        if key in selected and selected[key] != value:
            raise ValueError("Ambiguous provider inventory. Retry discovery")
        selected[key] = value
    return [selected[k] for k in sorted(selected)]


def clone_url(config, entry, allow_local=False):
    provider = config["providers"].get(entry["provider"])
    if not provider:
        raise ValueError("Missing provider")
    project = org.identifier(entry["project"])
    if provider["kind"] == "catalog":
        url = provider["repositories"].get(project)
        if not isinstance(url, str) or not url or any(c.isspace() for c in url):
            raise ValueError("Project missing from approved catalog")
        parts = urlsplit(url)
        if parts.query or parts.fragment or parts.password or "\\" in url:
            raise ValueError("Use an approved Git URL without credentials")
        if allow_local and url.startswith("file:///") and not parts.netloc:
            return url
        if (parts.scheme == "https" and parts.username is None or parts.scheme == "ssh") and parts.hostname:
            return url
        raise ValueError("Use HTTPS or SSH. Local test remotes need --allow-local")
    github = provider["kind"] == "github"
    if github and "/" in project:
        raise ValueError("Use a project within the configured organization")
    host = provider.get("origin", "https://github.com" if github else "https://gitlab.com")
    return f"{host}/{provider['namespace']}/{project}.git"
