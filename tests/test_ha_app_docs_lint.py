"""Run the composite action's Bash step against isolated, synthetic docs."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml


ACTION = Path(__file__).resolve().parents[1] / ".github/actions/ha-app-docs-lint"
STEP = yaml.safe_load((ACTION / "action.yml").read_text())["runs"]["steps"][-1]
BADGE = "https://my.home-assistant.io/redirect/supervisor_store/"


class DocsLintTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "workspace"
        self.root.mkdir()
        (self.root / "README.md").write_text(BADGE)
        self.outside = self.root.parent / "outside.md"
        self.outside.write_text(BADGE)

    def lint(self, paths="", profile="addon"):
        return subprocess.run(
            ["bash", "-c", STEP["run"]],
            cwd=self.root,
            env={
                "PATH": os.path.dirname(sys.executable) + os.pathsep + os.defpath,
                "GITHUB_WORKSPACE": str(self.root),
                "GITHUB_ACTION_PATH": str(ACTION),
                "HADOCS_PROFILE": profile,
                "HADOCS_PATHS": paths,
            },
            capture_output=True, text=True, timeout=10,
        )

    def assert_rejected(self, paths):
        result = self.lint(paths)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("unsafe documentation path", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_options_are_never_parsed_as_arguments(self):
        for value in ("--rules=other.json", "--rules other.json", "--profile=addon",
                      "--help", "-h", "--", "--ru=other.json"):
            with self.subTest(value=value):
                self.assert_rejected("README.md " + value)

    def test_workspace_boundary(self):
        for path in (str(self.outside), str(self.root / "README.md"), "../outside.md",
                     "docs/../README.md", "README.md\nother.md", "README.md\rother.md"):
            with self.subTest(path=path):
                self.assert_rejected(path)

    def test_metadata_and_special_files_are_not_documents(self):
        (self.root / ".git").mkdir()
        (self.root / ".git/fixture.md").write_text(BADGE)
        (self.root / "link.md").symlink_to(".git/fixture.md")
        self.assert_rejected(".git/fixture.md")
        self.assert_rejected("link.md")
        if hasattr(os, "mkfifo"):
            os.mkfifo(self.root / "pipe.md")
            self.assert_rejected("pipe.md")

    def test_explicit_and_discovered_links(self):
        docs = self.root / "docs"
        docs.mkdir()
        (docs / "link.md").symlink_to(self.outside)
        for path in ("docs/link.md", "docs", ""):
            with self.subTest(path=path):
                self.assert_rejected(path)

    def test_directory_link_and_default_scan(self):
        (self.root / "docs").symlink_to(self.root.parent, target_is_directory=True)
        for path in ("docs", "docs/outside.md", ""):
            with self.subTest(path=path):
                self.assert_rejected(path)

    def test_defaults_and_in_tree_deduplication(self):
        self.assertEqual(self.lint().returncode, 0)
        docs = self.root / "docs"
        docs.mkdir()
        (docs / "alias.md").symlink_to("../README.md")
        (docs / "guide.md").write_text("Installation")
        (docs / "CHANGELOG.md").write_text("Add-on Store")
        for paths in ("", "README.md docs", "docs ./README.md"):
            with self.subTest(paths=paths):
                result = self.lint(paths)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("scanned 2 file(s), 0 missing, 1 changelog", result.stderr)

    def test_changelog_link_cannot_supply_a_badge(self):
        (self.root / "CHANGELOG.md").write_text(BADGE)
        (self.root / "alias.md").symlink_to("CHANGELOG.md")
        (self.root / "README.md").write_text("Installation")
        result = self.lint("README.md alias.md")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("INSTALL_BADGE_REQUIRED", result.stderr)
        self.assertIn("1 changelog(s) skipped", result.stderr)

    def test_only_explicit_changelogs_can_skip_all_docs(self):
        docs = self.root / "docs"
        docs.mkdir()
        (docs / "CHANGELOG.md").write_text(BADGE)
        (self.root / "README.md").unlink()
        (self.root / "README.md").symlink_to("docs/CHANGELOG.md")
        for paths in ("", "docs", "README.md", "README.md docs/CHANGELOG.md"):
            with self.subTest(paths=paths):
                result = self.lint(paths)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("NO_DOCS", result.stderr)
        result = self.lint("docs/CHANGELOG.md")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("scanned 0 file(s)", result.stderr)

    def test_directory_scan_does_not_follow_nested_directory_links(self):
        docs = self.root / "docs"
        docs.mkdir()
        outside = self.root.parent / "other"
        outside.mkdir()
        (outside / "guide.md").write_text("Add-on Store")
        (docs / "link").symlink_to(outside, target_is_directory=True)
        for paths in ("docs/link", "docs/link/guide.md"):
            with self.subTest(paths=paths):
                self.assert_rejected(paths)
        result = self.lint()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("scanned 1 file(s)", result.stderr)

    def test_ordinary_failures_keep_relative_diagnostics(self):
        (self.root / "README.md").write_text("Add-on Store")
        for paths, profile, expected in (
            ("absent.md", "addon", "MISSING_PATH"),
            ("README.md", "hacs-frontend", "SECTION_MARKER"),
            ("", "addon", "ADDON_STORE"),
        ):
            with self.subTest(paths=paths, profile=profile):
                result = self.lint(paths, profile)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(expected, result.stderr)
                self.assertNotIn(str(self.root), result.stderr)
        self.assertIn("OFFENDING: README.md:1", self.lint().stderr)


if __name__ == "__main__":
    unittest.main()
