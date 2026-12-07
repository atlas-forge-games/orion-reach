"""Check the official main branch, prepare the chosen build and start the game."""

from __future__ import annotations

import hashlib
import http.client
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile


REPOSITORY = "atlas-forge-games/orion-reach"
API = f"https://api.github.com/repos/{REPOSITORY}"
# Git substitutes this value when it builds a source ZIP.
ARCHIVE_COMMIT = "$Format:%H$"
SHA = re.compile(r"[0-9a-f]{40}")
LOCAL = "local"
UPDATE_ERRORS = (OSError, ValueError, KeyError, TypeError, http.client.HTTPException,
                 subprocess.SubprocessError, zipfile.BadZipFile)


def say(message):
    print(message, flush=True)


def github(url, timeout=6):
    request = urllib.request.Request(url, headers={"User-Agent": "Age-of-the-Stars-launcher"})
    return urllib.request.urlopen(request, timeout=timeout)


def version(source):
    match = re.search(rb"""(?m)^__version__\s*=\s*["'](\d+(?:\.\d+)*)["']""", source)
    if not match:
        raise ValueError("unrecognized game version")
    return tuple(map(int, match[1].split(b".")))


def game_version(folder):
    return version((folder / "orion" / "__init__.py").read_bytes())


def has_game(folder):
    return all((folder / name).is_file() for name in ("main.py", "requirements.txt", "orion/__init__.py"))


def reserved_name(name):
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(name)
    return PureWindowsPath(name).is_reserved()


def fingerprint(requirements):
    return hashlib.sha256(requirements.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def interpreter(cache, base, deps):
    if deps == base:
        return Path(sys.executable)
    folder = cache / "envs" / deps
    return folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def prepare_runtime(requirements, cache, base):
    deps = fingerprint(requirements)
    python = interpreter(cache, base, deps)
    ready = cache / ("ready-" + deps)
    if python.is_file() and ready.is_file():
        return deps
    if not python.is_file():
        subprocess.run([sys.executable, "-m", "venv", cache / "envs" / deps], check=True)
    subprocess.run([python, "-m", "pip", "--disable-pip-version-check", "--no-input",
                    "install", "--retries", "1", "--timeout", "8", "-r", requirements],
                   cwd=requirements.parent, check=True)
    ready.touch()
    return deps


def update_checkout(root, cache, base):
    def git(*args, timeout=15):
        result = subprocess.run(
            ["git", "-c", "credential.interactive=false", *args], cwd=root,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout, check=True,
        )
        return result.stdout

    if git("rev-parse", "--abbrev-ref", "HEAD").strip() != b"main":
        say("Using the current checkout. Automatic updates apply to the game's main branch.")
        return
    remote = git("config", "--get", "remote.origin.url").decode().strip().lower()
    if remote.rstrip("/").removesuffix(".git") not in {
        f"https://github.com/{REPOSITORY}", f"git@github.com:{REPOSITORY}",
        f"ssh://git@github.com/{REPOSITORY}",
    }:
        say("Using the current checkout. Its origin differs from the official game repository.")
        return
    if git("status", "--porcelain", "--untracked-files=no").strip():
        say("Local changes found. Starting your working copy.")
        return
    head = git("rev-parse", "HEAD").decode().strip()
    advertised = git("ls-remote", "--exit-code", "origin", "refs/heads/main", timeout=8)
    if advertised.split()[0].decode() == head:
        return
    git("fetch", "--quiet", "--no-tags", "origin",
        "+refs/heads/main:refs/remotes/origin/main", timeout=90)
    target = git("rev-parse", "refs/remotes/origin/main").decode().strip()
    try:
        git("merge-base", "--is-ancestor", "HEAD", target)
    except subprocess.CalledProcessError as error:
        if error.returncode != 1:
            raise
        say("Local commits found. Starting your working copy.")
        return
    if version(git("show", f"{target}:orion/__init__.py")) < game_version(root):
        say("Your installed game version is newer. Keeping it.")
        return
    # Prepare a changed dependency set before moving the working tree.
    requirements = cache / "pending-requirements.txt"
    requirements.write_bytes(git("show", f"{target}:requirements.txt"))
    if fingerprint(requirements) != fingerprint(root / "requirements.txt"):
        prepare_runtime(requirements, cache, base)
    git("merge", "--ff-only", "--no-autostash", "--no-overwrite-ignore", target, timeout=90)
    say(f"Updated to {target[:8]}.")


def download_snapshot(sha, builds):
    target = builds / sha
    if has_game(target):
        return target
    if target.is_dir():
        shutil.rmtree(target)
    say(f"Downloading game update {sha[:8]} ...")
    with tempfile.TemporaryDirectory(prefix="stage-", dir=builds) as temp:
        stage = Path(temp)
        archive = stage / "game.zip"
        with github(f"https://github.com/{REPOSITORY}/archive/{sha}.zip", timeout=30) as response:
            with archive.open("wb") as output:
                shutil.copyfileobj(response, output, length=1024 * 1024)
        prefix = "orion-reach-" + sha
        with zipfile.ZipFile(archive) as source:
            for entry in source.infolist():
                parts = entry.filename.rstrip("/").split("/")
                if (parts[0] != prefix or stat.S_ISLNK(entry.external_attr >> 16)
                        or any(not part or part in {".", ".."} or part.endswith((" ", "."))
                               or re.search(r'[<>:"\\|?*\x00-\x1f]', part)
                               or reserved_name(part) for part in parts)):
                    raise ValueError("unexpected path in game archive")
            source.extractall(stage)
        game = stage / prefix
        if not has_game(game):
            raise ValueError("incomplete game archive")
        # A partial download or extraction can never become the installed build.
        game.rename(target)
    return target


def zip_update(current, installed, builds, root):
    with github(f"{API}/git/ref/heads/main") as response:
        sha = json.load(response)["object"]["sha"]
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise ValueError("unexpected GitHub commit ID")
    bundled = root / "tools" / "windows_launcher.py"
    using_bundled = bundled == Path(__file__).resolve()
    if sha == installed or (current == root and using_bundled and sha == ARCHIVE_COMMIT):
        return current
    # A manually applied update can be ahead of main even on the first launch.
    with github(f"https://raw.githubusercontent.com/{REPOSITORY}/{sha}/orion/__init__.py") as response:
        if version(response.read()) < game_version(current):
            say("Your installed game version is newer. Keeping it.")
            return current
    return download_snapshot(sha, builds)


def saved_build(root, builds, revision):
    if SHA.fullmatch(revision):
        candidate = builds / revision
        if has_game(candidate):
            try:
                if game_version(candidate) >= game_version(root):
                    return candidate
            except (OSError, ValueError):
                pass  # Recover from a manually removed or damaged cached build.
    return root


def clean_builds(builds, keep):
    for folder in builds.iterdir():
        if folder != keep and (SHA.fullmatch(folder.name) or folder.name.startswith("stage-")):
            shutil.rmtree(folder, ignore_errors=True)


def select_build(root, cache, db):
    db.execute("CREATE TABLE IF NOT EXISTS install (id INTEGER PRIMARY KEY, base TEXT, revision TEXT, deps TEXT)")
    row = db.execute("SELECT base, revision FROM install WHERE id=1").fetchone()
    base, revision = row if row else (fingerprint(root / "requirements.txt"), LOCAL)
    builds = cache / "builds"
    builds.mkdir(exist_ok=True)
    checkout = (root / ".git").exists()
    current = root if checkout else saved_build(root, builds, revision)
    clean_builds(builds, current)
    chosen = current
    try:
        say("Checking GitHub for game updates ...")
        if checkout:
            update_checkout(root, cache, base)
        else:
            installed = current.name if current != root else ""
            chosen = zip_update(current, installed, builds, root)
    except UPDATE_ERRORS as error:
        say(f"Update unavailable ({error}). Starting the installed game.")
    try:
        deps = prepare_runtime(chosen / "requirements.txt", cache, base)
    except UPDATE_ERRORS as error:
        if chosen == current:
            raise
        say(f"Could not prepare the update ({error}). Starting the installed game.")
        chosen = current
        deps = prepare_runtime(chosen / "requirements.txt", cache, base)
    revision = LOCAL if chosen == root else chosen.name
    db.execute("INSERT OR REPLACE INTO install VALUES (1, ?, ?, ?)", (base, revision, deps))
    # A ZIP installation keeps its original shortcut and adopts the published updater.
    launcher = cache / "launcher.py"
    if chosen == root:
        launcher.unlink(missing_ok=True)
    elif chosen != current or not launcher.exists():
        published = chosen / "tools" / "windows_launcher.py"
        if published.is_file():
            pending = cache / "launcher.tmp"
            shutil.copyfile(published, pending)
            pending.replace(launcher)


def launch(root, args):
    cache = root / ".venv" / "orion-updates"
    cache.mkdir(parents=True, exist_ok=True)
    # The transaction also locks the installed files across concurrent launchers.
    # Multiple games can share a build. Updating and pruning require exclusive access.
    db = sqlite3.connect(cache / "install.sqlite", timeout=0, isolation_level=None)
    try:
        try:
            db.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as error:
            if "locked" not in str(error).lower():
                raise
            say("Another launcher is open. Using the installed build.")
        else:
            select_build(root, cache, db)
            db.commit()
        db.execute("PRAGMA busy_timeout=300000")
        db.execute("BEGIN")
        base, revision, deps = db.execute("SELECT base, revision, deps FROM install WHERE id=1").fetchone()
        game = root if revision == LOCAL else cache / "builds" / revision
        # Keep relative save and screenshot paths anchored to the user's game folder.
        if game != root and (root / "balance.json").is_file():
            args = ["--balance", str(root / "balance.json"), *args]
        return subprocess.call([interpreter(cache, base, deps), game / "main.py", *args], cwd=root)
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(launch(Path.cwd(), sys.argv[1:]))
