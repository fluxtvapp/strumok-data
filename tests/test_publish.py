"""Публикация на сервере GitHub: имени у git там нет, а в main за время сборки могли поправить подборки."""
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "robot/publish.sh")


class PublishTest(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.box = box.name
        settings = os.path.join(self.box, "gitconfig")
        with open(settings, "w") as f:
            f.write("[user]\n\tuseConfigOnly = true\n[init]\n\tdefaultBranch = main\n")
        self.env = {"PATH": os.environ["PATH"], "HOME": self.box, "GIT_CONFIG_GLOBAL": settings, "GIT_CONFIG_NOSYSTEM": "1"}
        self.git(self.box, "init", "--bare", "origin")
        self.robot, self.person = self.clone("robot"), None
        self.write(self.robot, {"catalog.bin": "old", "held.json": "{}", "collections.json": "old"})
        self.commit(self.robot)
        self.person = self.clone("person")
        self.write(self.robot, {"catalog.bin": "new", "held.json": "{1}", "report.md": "Файл обновлён."})

    def git(self, folder, *args, **env):
        return subprocess.run(["git", *args], cwd=folder, env={**self.env, **env}, check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True).stdout

    def clone(self, name):
        self.git(self.box, "clone", "origin", name)
        return os.path.join(self.box, name)

    def write(self, folder, files):
        for name, text in files.items():
            with open(os.path.join(folder, name), "w") as f:
                f.write(text)

    def commit(self, folder):
        who = {f"GIT_{role}_{what}": "person" for role in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
        self.git(folder, "add", "-A", **who)
        self.git(folder, "commit", "-m", "x", **who)
        self.git(folder, "push", "origin", "HEAD:main", **who)

    def published(self):
        done = subprocess.run(["bash", SCRIPT], cwd=self.robot, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.git(self.person, "fetch", "origin")
        return {name: self.git(self.person, "show", f"origin/main:{name}") for name in ("catalog.bin", "held.json", "collections.json")}

    def test_published(self):
        self.assertEqual(self.published(), {"catalog.bin": "new", "held.json": "{1}", "collections.json": "old"})
        self.assertIn("Файл обновлён.", self.git(self.person, "log", "-1", "--format=%B", "origin/main"))

    def test_main_has_moved(self):
        self.write(self.person, {"collections.json": "new"})
        self.commit(self.person)
        self.assertEqual(self.published(), {"catalog.bin": "new", "held.json": "{1}", "collections.json": "new"})


if __name__ == "__main__":
    unittest.main()
