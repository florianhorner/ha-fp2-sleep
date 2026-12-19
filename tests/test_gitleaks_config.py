"""Exercise path and line matching with the same Gitleaks binary as CI."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
POLLER = Path("aqara_fp2_sleep/aqara_fp2_sleep_poller.py")


class PollerExceptions(unittest.TestCase):
    def test_only_public_lines_in_the_poller_are_exempt(self):
        lines = [
            line for line in (ROOT / POLLER).read_text().splitlines()
            if re.fullmatch(r'        "(?:appid|appkey)": "[a-zA-Z0-9]+",', line)
        ]
        self.assertEqual(len(lines), 10)
        altered = [
            re.sub(
                r'(?<=: ")[a-zA-Z0-9]+',
                lambda match: hashlib.sha256(line.encode()).hexdigest()[:len(match[0])],
                line,
            )
            for line in lines[:2]
        ]
        self.assertEqual({line.split('"')[1] for line in altered}, {"appid", "appkey"})
        extra = [line + "  # additional content" for line in lines[:2]]
        extra.extend("prefix " + line for line in lines[:2])
        other = Path("other") / POLLER
        fixtures = {POLLER: lines + altered + extra, other: lines + altered}

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "tree"
            config = ROOT / ".gitleaks.toml"
            report = Path(tmp) / "report.json"
            for path, content in fixtures.items():
                (root / path).parent.mkdir(parents=True)
                (root / path).write_text("\n".join(content) + "\n")
            result = subprocess.run(
                ["gitleaks", "dir", "--config", str(config), "--redact", "--no-banner",
                 "--log-level", "error", "--exit-code", "23", "--report-format", "json",
                 "--report-path", str(report), "."],
                cwd=root,
            )
            self.assertEqual(result.returncode, 23)
            detected = {
                (Path(entry["File"]), entry["StartLine"])
                for entry in json.loads(report.read_text())
            }
        expected = {
            (path, number)
            for path, content in fixtures.items()
            for number in range(1, len(content) + 1)
            if path != POLLER or number > len(lines)
        }
        self.assertEqual(detected, expected)


if __name__ == "__main__":
    unittest.main()
