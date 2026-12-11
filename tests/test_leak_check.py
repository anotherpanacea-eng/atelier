"""The private-word leak check catches what a push would publish and never prints the word."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "leak_check.py"
# Invented words; the real list lives only in the ATELIER_LEAK_WORDS secret.
WORDS = "# invented test words\nZorblatt\nquindle mere\n"


def git(repo, *args, env=None):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          check=True, env=None if env is None else {**os.environ, **env}
                          ).stdout.strip()


def commit(repo, files, message, env=None):
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message, env=env)
    return git(repo, "rev-parse", "HEAD")


class LeakCheckTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "test@example.com")
        git(self.repo, "config", "user.name", "Test")
        self.base = commit(self.repo, {"README.md": "a generic plate\n"}, "start")

    def run_check(self, *args, words=WORDS, cwd=None):
        env = {k: v for k, v in os.environ.items()
               if k not in ("ATELIER_LEAK_WORDS", "LEAK_WORDS_FILE", "LEAK_PROSE_FINGERPRINTS")}
        if words is not None:
            env["ATELIER_LEAK_WORDS"] = words
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.repo,
                              env=env, capture_output=True, text=True)

    def assert_flags(self, result):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for word in ("zorblatt", "quindle"):
            self.assertNotIn(word, (result.stdout + result.stderr).lower())

    def test_clean_range_passes(self):
        commit(self.repo, {"notes.md": "a zorblattish adjective and a mere quindle\n"}, "notes")
        result = self.run_check("--range", f"{self.base}..HEAD")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_word_in_a_file_added_then_removed_is_caught(self):
        commit(self.repo, {"skills/x.md": "Painted for ZORBLATT.\n"}, "add")
        (self.repo / "skills/x.md").unlink()
        git(self.repo, "commit", "-qam", "remove")
        result = self.run_check("--range", f"{self.base}..HEAD")
        self.assert_flags(result)
        self.assertIn("skills/x.md", result.stdout)

    def test_phrase_across_whitespace_and_inside_identifier_is_caught(self):
        commit(self.repo, {"a.py": "zorblatt_plate = 1\n", "b.md": "the Quindle \t Mere plate\n"},
               "add")
        result = self.run_check("--range", f"{self.base}..HEAD")
        self.assert_flags(result)
        self.assertIn("a.py", result.stdout)
        self.assertIn("b.md", result.stdout)

    def test_phrase_wrapped_across_a_line_break_is_caught(self):
        commit(self.repo, {"w.md": "intro\npainted for quindle\nmere at dawn\n"}, "add")
        for args in (("--range", f"{self.base}..HEAD"), ("--all",)):
            with self.subTest(args=args):
                result = self.run_check(*args)
                self.assert_flags(result)
                self.assertIn("w.md", result.stdout)
                self.assertIn(":2: private word #2", result.stdout)

    def test_phrase_joined_by_punctuation_or_wrapped_in_a_comment_is_caught(self):
        # A two-word name turns up as a slug, an identifier, or a wrapped "#" comment or quote.
        cases = {"studies/quindle-mere/a.txt": "generic\n",
                 "s.py": "quindle_mere = 1\n",
                 "c.py": "class QuindleMere:\n    pass\n",
                 "w.py": "x = 1  # painted for quindle\n# mere at dawn\n",
                 "q.md": "> painted for quindle\n> mere at dawn\n"}
        for name, text in cases.items():
            with self.subTest(name=name):
                git(self.repo, "reset", "-q", "--hard", self.base)
                commit(self.repo, {name: text}, "add")
                for args in (("--range", f"{self.base}..HEAD"), ("--all",)):
                    result = self.run_check(*args)
                    self.assert_flags(result)
                    self.assertIn("private word #2", result.stdout)

    def test_word_in_a_latin_1_file_is_caught(self):
        (self.repo / "l.txt").write_bytes("a study of zo\u00eb\n".encode("latin-1"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "add")
        for args in (("--range", f"{self.base}..HEAD"), ("--all",)):
            with self.subTest(args=args):
                result = self.run_check(*args, words=WORDS + "zo\u00eb\n")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("l.txt", result.stdout)

    def test_all_from_a_subdirectory_still_scans_the_whole_tree(self):
        commit(self.repo, {"d.md": "zorblatt\n", "sub/clean.md": "generic\n"}, "add")
        result = self.run_check("--all", cwd=self.repo / "sub")
        self.assert_flags(result)
        self.assertIn("d.md", result.stdout)

    def test_non_ascii_word_in_a_path_is_caught_and_never_printed(self):
        words = WORDS + "zo\u00eb\n"
        for content in ("generic\n", "zorblatt\n"):
            with self.subTest(content=content):
                commit(self.repo, {"studies/zo\u00eb/notes.md": content}, "add " + content)
                result = self.run_check("--range", f"{self.base}..HEAD", words=words)
                self.assert_flags(result)
                self.assertIn("private word #3", result.stdout)
                out = result.stdout + result.stderr
                for leak in ("zo\u00eb", "\\303\\253", "\\303", "zo\\"):
                    self.assertNotIn(leak, out)

    def test_word_in_an_author_or_committer_identity_is_caught(self):
        identities = [{"GIT_AUTHOR_NAME": "Zorblatt Pen"},
                      {"GIT_AUTHOR_EMAIL": "zorblatt@example.com"},
                      {"GIT_COMMITTER_NAME": "Quindle Mere"},
                      {"GIT_COMMITTER_EMAIL": "zorblatt@example.com"}]
        for number, env in enumerate(identities):
            with self.subTest(env=env):
                git(self.repo, "reset", "-q", "--hard", self.base)
                commit(self.repo, {f"i{number}.md": "generic\n"}, "generic", env=env)
                result = self.run_check("--range", f"{self.base}..HEAD")
                self.assert_flags(result)
                self.assertIn("identity", result.stdout)

    def test_git_failure_does_not_echo_the_range(self):
        result = self.run_check("--range", f"{self.base}..zorblatt-branch")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("zorblatt", (result.stdout + result.stderr).lower())
        self.assertIn("git log failed", result.stderr)

    def test_word_in_a_commit_message_is_caught(self):
        commit(self.repo, {"c.md": "generic\n"}, "study for quindle   mere")
        result = self.run_check("--range", f"{self.base}..HEAD")
        self.assert_flags(result)
        self.assertIn("message", result.stdout)

    def test_word_in_a_merge_resolution_is_caught(self):
        git(self.repo, "checkout", "-q", "-b", "side")
        commit(self.repo, {"m.md": "side\n"}, "side")
        git(self.repo, "checkout", "-q", "main")
        commit(self.repo, {"m.md": "main\n"}, "main")
        subprocess.run(["git", "-C", str(self.repo), "merge", "-q", "side"], capture_output=True)
        (self.repo / "m.md").write_text("resolved for zorblatt\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "merge side")
        self.assert_flags(self.run_check("--range", f"{self.base}..HEAD"))

    def test_word_in_a_path_is_caught(self):
        commit(self.repo, {"studies/zorblatt/plate.md": "generic\n"}, "add")
        self.assert_flags(self.run_check("--range", f"{self.base}..HEAD"))

    def test_all_scans_the_tracked_tree(self):
        commit(self.repo, {"d.md": "zorblatt\n"}, "add")
        self.assert_flags(self.run_check("--all"))

    def test_missing_word_list_warns_and_passes(self):
        commit(self.repo, {"d.md": "zorblatt\n"}, "add")
        result = self.run_check("--range", f"{self.base}..HEAD", words=None)
        self.assertEqual(result.returncode, 0)
        self.assertIn("warning", result.stderr)

    def test_words_file_option(self):
        commit(self.repo, {"d.md": "zorblatt\n"}, "add")
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
            fh.write(WORDS)
        self.addCleanup(os.unlink, fh.name)
        self.assert_flags(self.run_check("--all", "--words-file", fh.name, words=None))

    def test_words_file_env_var(self):
        commit(self.repo, {"d.md": "zorblatt\n"}, "add")
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
            fh.write(WORDS)
        self.addCleanup(os.unlink, fh.name)
        env = {k: v for k, v in os.environ.items()
               if k not in ("ATELIER_LEAK_WORDS", "LEAK_PROSE_FINGERPRINTS")}
        env["LEAK_WORDS_FILE"] = fh.name
        result = subprocess.run([sys.executable, str(SCRIPT), "--all"], cwd=self.repo, env=env,
                                capture_output=True, text=True)
        self.assert_flags(result)


# An invented "private" paragraph: no names or paths, nothing the word list could match.
PRIVATE = ("the kettle had been cold for an hour before anyone admitted that the argument "
           "was over and that nobody had won it, least of all the one who kept talking")


class ProseFingerprintTest(unittest.TestCase):
    """Private prose pasted with no name attached is caught, and never echoed."""

    def setUp(self):
        LeakCheckTest.setUp(self)
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        import prose_fingerprint
        src = self.repo.parent / f"{self.repo.name}-private"
        src.mkdir()
        self.addCleanup(shutil.rmtree, src, True)
        (src / "chapter.md").write_text(PRIVATE + "\n", encoding="utf-8")
        self.fp = src / "fp.txt.gz"
        prose_fingerprint.build([src], [], self.fp, 0, set())

    run_check = LeakCheckTest.run_check

    def test_pasted_prose_is_caught_without_echo(self):
        pasted = PRIVATE.upper().replace(" that ", " --\nthat ").replace(",", ";")
        commit(self.repo, {"notes.md": f"# notes\n\n> {pasted}\n"}, "add")
        result = self.run_check("--range", f"{self.base}..HEAD", "--prose-fingerprints",
                                str(self.fp), words=None)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(":3: private prose (", result.stdout)
        self.assertNotIn("kettle", (result.stdout + result.stderr).lower())

    def test_prose_in_a_commit_message_is_caught(self):
        commit(self.repo, {"d.md": "generic\n"}, PRIVATE)
        result = self.run_check("--range", f"{self.base}..HEAD", "--prose-fingerprints",
                                str(self.fp), words=None)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("message:1: private prose", result.stdout)

    def test_short_overlap_passes(self):
        short = " ".join(PRIVATE.split()[:8])  # below the twelve-word floor
        commit(self.repo, {"d.md": f"{short} and then something else\n"}, "add")
        result = self.run_check("--all", "--prose-fingerprints", str(self.fp), words=None)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_named_but_unusable_fingerprint_file_fails_closed(self):
        for name, body in (("empty.txt", "# header only\n"), ("junk.txt", "not a hash\n"),
                           ("binary.txt", "caf\u00e9\n")):
            bad = self.repo.parent / f"{self.repo.name}-{name}"
            bad.write_text(body, encoding="utf-8")
            self.addCleanup(bad.unlink)
            result = self.run_check("--all", "--prose-fingerprints", str(bad), words=None)
            self.assertEqual(result.returncode, 2, name + result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
