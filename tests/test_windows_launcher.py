import io
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tools import windows_launcher as launcher


SHA = "1" * 40
GAME = """from pathlib import Path
import sys
with open('played.txt', 'a', encoding='utf8') as out:
    print(Path(__file__).parent, repr(sys.argv[1:]), file=out)
"""


def version_file(number):
    return f'__version__ = "{number}"\n'.encode()


def write_game(folder, number="0.98.5"):
    (folder / "orion").mkdir(parents=True)
    (folder / "orion/__init__.py").write_bytes(version_file(number))
    (folder / "main.py").write_text(GAME)
    (folder / "requirements.txt").write_text("")


def archive(number, extra=None):
    data = io.BytesIO()
    files = {"main.py": GAME, "orion/__init__.py": version_file(number), "requirements.txt": ""}
    files.update(extra or {})
    with zipfile.ZipFile(data, "w") as out:
        for path, content in files.items():
            out.writestr(f"orion-reach-{SHA}/{path}", content)
    return data.getvalue()


def git(folder, *args):
    return subprocess.check_output(["git", "-C", folder, *args], stderr=subprocess.PIPE).decode().strip()


class LauncherTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name).resolve()
        self.game = self.work / "Game With Spaces"
        write_game(self.game)
        self.cache = self.game / ".venv/orion-updates"
        self.cache.mkdir(parents=True)
        (self.cache / ("ready-" + launcher.fingerprint(self.game / "requirements.txt"))).touch()
        self.build = self.cache / "builds" / SHA
        self.offline = False
        self.payload = archive("0.98.6")
        self.version = "0.98.6"
        self.downloads = 0
        self.api = self.enter_patch(patch.object(launcher, "github", side_effect=self.github))
        self.enter_patch(patch.object(launcher, "say"))

    def enter_patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def github(self, url, timeout=6):
        if self.offline:
            raise OSError("offline")
        if url.endswith("/git/ref/heads/main"):
            return io.BytesIO(json.dumps({"object": {"sha": SHA}}).encode())
        if url.endswith("/orion/__init__.py"):
            return io.BytesIO(version_file(self.version))
        if url.endswith(f"/archive/{SHA}.zip"):
            self.downloads += 1
            return io.BytesIO(self.payload)
        self.fail(f"unexpected URL {url}")

    def play(self):
        self.assertEqual(0, launcher.launch(self.game, ["--skip-intro"]))
        return (self.game / "played.txt").read_text().splitlines()[-1]

    def test_zip_updates_reuses_build_and_plays_offline(self):
        save = self.game / "saves" / "game.json"
        save.parent.mkdir()
        save.write_text("original save")
        (self.game / "balance.json").write_text("{}")
        launched = self.play()
        self.assertIn(str(self.build), launched)
        self.assertIn("--balance", launched)
        self.assertIn("--skip-intro", launched)
        self.assertEqual(launched, self.play())
        self.offline = True
        self.assertEqual(launched, self.play())
        self.assertEqual(self.downloads, 1)
        self.assertEqual(save.read_text(), "original save")
        self.assertEqual(launcher.game_version(self.game), (0, 98, 5))

    def test_older_remote_and_first_offline_launch_use_bundled_game(self):
        self.version = "0.98.4"
        self.assertTrue(self.play().startswith(str(self.game) + " "))
        self.offline = True
        self.assertTrue(self.play().startswith(str(self.game) + " "))
        self.assertEqual(self.downloads, 0)

    def test_fresh_github_zip_with_exported_commit_skips_download(self):
        with patch.object(launcher, "__file__", str(self.game / "tools/windows_launcher.py")), \
                patch.object(launcher, "ARCHIVE_COMMIT", SHA):
            self.assertTrue(self.play().startswith(str(self.game) + " "))
        self.assertEqual(self.api.call_count, 1)
        self.assertEqual(self.downloads, 0)

    def test_invalid_archive_preserves_installed_game_and_retry_works(self):
        for payload in (b"incomplete", archive("0.98.6", {"../escape": "data"})):
            self.payload = payload
            self.assertTrue(self.play().startswith(str(self.game) + " "))
            self.assertFalse(self.build.exists())
        self.payload = archive("0.98.6")
        self.assertIn(str(self.build), self.play())

    def test_missing_update_dependency_preserves_previous_runtime(self):
        self.payload = archive("0.98.6", {"requirements.txt": "new-game-dependency\n"})
        with patch.object(launcher.subprocess, "run", side_effect=OSError("could not create environment")):
            self.assertTrue(self.play().startswith(str(self.game) + " "))
        self.assertTrue(self.build.is_dir())

    def test_zip_adopts_the_published_launcher(self):
        helper = "# updated launcher\n"
        self.payload = archive("0.98.6", {"tools/windows_launcher.py": helper})
        self.play()
        self.assertEqual((self.cache / "launcher.py").read_text(), helper)

    def test_simultaneous_launch_uses_build_already_in_play(self):
        self.play()
        db = sqlite3.connect(self.cache / "install.sqlite")
        try:
            db.execute("BEGIN")
            db.execute("SELECT * FROM install").fetchall()
            self.api.reset_mock()
            self.assertIn(str(self.build), self.play())
            self.api.assert_not_called()
        finally:
            db.close()

    def init_git(self):
        origin = self.work / "upstream"
        write_game(origin)
        git(origin, "init", "-b", "main")
        git(origin, "config", "user.name", "Launcher Test")
        git(origin, "config", "user.email", "test@example.invalid")
        git(origin, "add", ".")
        git(origin, "commit", "-m", "Original")
        clone = self.work / "clone"
        git(self.work, "clone", "--quiet", str(origin), str(clone))
        shutil.copytree(self.cache, clone / ".venv/orion-updates")
        self.game = clone
        url = f"https://github.com/{launcher.REPOSITORY}.git"
        git(clone, "remote", "set-url", "origin", url)
        git(clone, "config", f"url.{origin.as_uri()}.insteadOf", url)
        (origin / "orion/__init__.py").write_bytes(version_file("0.98.6"))
        git(origin, "commit", "-am", "New build")
        return origin

    def test_clean_clone_fast_forwards_and_runs_new_build(self):
        origin = self.init_git()
        self.play()
        self.assertEqual(git(self.game, "rev-parse", "HEAD"), git(origin, "rev-parse", "HEAD"))
        self.assertEqual(launcher.game_version(self.game), (0, 98, 6))
        self.api.assert_not_called()

    def test_working_changes_and_feature_branches_stay_local(self):
        self.init_git()
        head = git(self.game, "rev-parse", "HEAD")
        entry = self.game / "main.py"
        entry.write_text(GAME + "# local work\n")
        self.play()
        self.assertIn("# local work", entry.read_text())
        self.assertEqual(git(self.game, "rev-parse", "HEAD"), head)
        git(self.game, "restore", "main.py")
        git(self.game, "switch", "-c", "experiment")
        self.play()
        self.assertEqual(git(self.game, "rev-parse", "HEAD"), head)
        self.assertEqual(git(self.game, "branch", "--show-current"), "experiment")

    def test_git_keeps_an_ignored_file_that_would_be_overwritten(self):
        origin = self.init_git()
        head = git(self.game, "rev-parse", "HEAD")
        (self.game / ".git/info/exclude").write_text("notes.txt\n")
        (self.game / "notes.txt").write_text("local notes")
        (origin / "notes.txt").write_text("published notes")
        git(origin, "add", "notes.txt")
        git(origin, "commit", "-m", "New file")
        self.play()
        self.assertEqual(git(self.game, "rev-parse", "HEAD"), head)
        self.assertEqual((self.game / "notes.txt").read_text(), "local notes")

    def test_git_dependency_failure_does_not_move_checkout(self):
        origin = self.init_git()
        head = git(self.game, "rev-parse", "HEAD")
        (origin / "requirements.txt").write_text("new-game-dependency\n")
        git(origin, "commit", "-am", "New dependency")
        prepare = launcher.prepare_runtime

        def prepare_if_installed(requirements, cache, base):
            if requirements.name == "pending-requirements.txt":
                raise OSError("package unavailable")
            return prepare(requirements, cache, base)

        with patch.object(launcher, "prepare_runtime", side_effect=prepare_if_installed):
            self.play()
        self.assertEqual(git(self.game, "rev-parse", "HEAD"), head)

    def test_divergence_and_offline_git_preserve_local_commits(self):
        self.init_git()
        (self.game / "local-note.txt").write_text("keep")
        git(self.game, "add", "local-note.txt")
        git(self.game, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-m", "Local commit")
        head = git(self.game, "rev-parse", "HEAD")
        self.play()
        self.assertEqual(git(self.game, "rev-parse", "HEAD"), head)
        (self.work / "upstream").rename(self.work / "offline")
        self.play()
        self.assertEqual(git(self.game, "rev-parse", "HEAD"), head)
