"""Refresh the marked sections in the three EASE READMEs. Standard library only."""
import json
import os
import re
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ORG = "DUT-Echo-GameStudio"
START = "<!-- contributors:start -->"
END = "<!-- contributors:end -->"
FILES = ("README.md", "README.zh-CN.md", "README.ja.md")


def fetch(path):
    request = Request("https://api.github.com/repos/" + path, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "EASE-contributors",
        "Authorization": "Bearer " + os.environ["GH_TOKEN"],
    })
    with urlopen(request, timeout=30) as response:
        return [] if response.status == 204 else json.load(response)


def collect(config, get=fetch):
    people = {}
    collaborators = set(config.get("collaborator_repositories", []))
    if not collaborators.issubset(config["repositories"]):
        raise ValueError("Choose collaborator sources from repositories only")
    excluded = {user.lower() for user in config.get("excluded_users", [])}

    def add(login):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", login):
            raise ValueError("Expected a GitHub username")
        people[login.lower()] = login

    for name in config["repositories"]:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
            raise ValueError("Use repository names within the EASE organization")
        repo = ORG + "/" + name
        info = get(repo)
        if info["visibility"] != "public" or info["full_name"].lower() != repo.lower():
            raise ValueError("Expected a listed public repository")
        if info["fork"]:
            raise ValueError("Forks include upstream contributors. Use additional_users instead.")
        sources = ["contributors?"]
        if name in collaborators:
            sources.append("collaborators?affiliation=direct&")
        for source in sources:
            page = 1
            while True:
                rows = get(f"{repo}/{source}per_page=100&page={page}")
                if not isinstance(rows, list):
                    raise ValueError("Unexpected GitHub response")
                for row in rows:
                    if row.get("type") == "User":
                        add(row["login"])
                if len(rows) < 100:
                    break
                page += 1
    if not people:
        raise ValueError("No GitHub contributors returned. Keeping the current list.")
    for login in config.get("additional_users", []):
        add(login)
    return sorted((v for k, v in people.items() if k not in excluded), key=str.lower)


def block(users):
    lines = [START, '<p align="center">']
    for login in users:
        lines.append(f'  <a href="https://github.com/{login}"><img src="https://github.com/{login}.png?size=112" width="56" height="56" alt="@{login}" title="@{login}"></a>')
    return "\n".join(lines + ["</p>", END])


def update(users, root=ROOT):
    changes = {}
    for filename in FILES:
        path = root / filename
        text = path.read_text(encoding="utf-8")
        if text.count(START) != 1 or text.count(END) != 1 or text.index(START) >= text.index(END):
            raise ValueError("Check contributor markers in " + filename)
        result = text.split(START)[0] + block(users) + text.split(END)[1]
        titles = {
            "README.md": ("## Contributors", "## Contributors & Collaborators"),
            "README.zh-CN.md": ("## Contributors · 贡献者", "## Contributors & Collaborators · 贡献者与协作者"),
            "README.ja.md": ("## Contributors · コントリビューター", "## Contributors & Collaborators · 貢献者と協力者"),
        }
        old, new = titles[filename]
        prefix, rest = result.split(START)
        result = prefix.replace("\n" + old + "\n", "\n" + new + "\n") + START + rest
        if result != text:
            changes[path] = result
    for path, result in changes.items():
        path.write_bytes(result.encode("utf-8"))


if __name__ == "__main__":
    settings = json.loads((ROOT / ".github/contributors.json").read_text(encoding="utf-8"))
    update(collect(settings))
