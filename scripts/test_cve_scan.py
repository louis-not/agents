#!/usr/bin/env python3
"""Unit tests for cve-scan.py. No live network or external binaries required.

Run:
    python3 -m unittest discover -s scripts -p 'test_cve_scan.py'
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT_PATH = Path(__file__).resolve().parent / "cve-scan.py"
SPEC = importlib.util.spec_from_file_location("cve_scan", SCRIPT_PATH)
assert SPEC and SPEC.loader
cve_scan = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cve_scan)


class TestCveScan(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = self.root / "sample-repo"
        self.repo.mkdir()
        self.cache = self.root / "cache"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_detect_manifests_all_ecosystems(self) -> None:
        (self.repo / "package-lock.json").write_text('{"lockfileVersion":3}', encoding="utf-8")
        (self.repo / "requirements.txt").write_text("requests==2.31.0\n", encoding="utf-8")
        (self.repo / "Cargo.lock").write_text("version = 3\n", encoding="utf-8")
        (self.repo / "go.sum").write_text("example.com/mod v1.0.0 h1:abc\n", encoding="utf-8")

        manifests = cve_scan.detect_manifests(self.repo)
        self.assertEqual(set(manifests.keys()), {"node", "python", "rust", "go"})
        self.assertEqual(manifests["node"][0].name, "package-lock.json")
        self.assertEqual(manifests["python"][0].name, "requirements.txt")
        self.assertEqual(manifests["rust"][0].name, "Cargo.lock")
        self.assertEqual(manifests["go"][0].name, "go.sum")

    def test_lockfile_hash_deterministic_and_sensitive(self) -> None:
        req = self.repo / "requirements.txt"
        req.write_text("flask==2.0.0\n", encoding="utf-8")
        m1 = cve_scan.detect_manifests(self.repo)
        h1 = cve_scan.compute_lockfile_hash(self.repo, m1)
        h2 = cve_scan.compute_lockfile_hash(self.repo, m1)
        self.assertEqual(h1, h2)
        self.assertEqual(len(h1), 64)

        req.write_text("flask==2.0.1\n", encoding="utf-8")
        h3 = cve_scan.compute_lockfile_hash(self.repo, cve_scan.detect_manifests(self.repo))
        self.assertNotEqual(h1, h3)

    def test_parse_npm_audit_v7(self) -> None:
        sample = json.dumps({
            "vulnerabilities": {
                "lodash": {
                    "severity": "high",
                    "range": "<4.17.21",
                    "fixAvailable": {"name": "lodash", "version": "4.17.21"},
                    "via": [
                        {
                            "source": 1065,
                            "cve": "CVE-2021-23337",
                            "title": "Command Injection in lodash",
                            "severity": "high",
                            "cvss": {"score": 7.2},
                        }
                    ],
                }
            }
        })
        vulns = cve_scan.parse_npm_audit(sample)
        self.assertEqual(len(vulns), 1)
        v = vulns[0]
        self.assertEqual(v["id"], "CVE-2021-23337")
        self.assertEqual(v["ecosystem"], "npm")
        self.assertEqual(v["package"], "lodash")
        self.assertEqual(v["fixed_version"], "4.17.21")
        self.assertEqual(v["severity"], "high")
        self.assertEqual(v["cvss"], 7.2)
        self.assertEqual(v["source"], "npm-audit")

    def test_parse_pip_audit(self) -> None:
        sample = json.dumps({
            "dependencies": [
                {
                    "name": "urllib3",
                    "version": "1.26.4",
                    "vulns": [
                        {
                            "id": "GHSA-q2q7-5pp4-w6pg",
                            "fix_versions": ["1.26.5"],
                            "severity": "moderate",
                            "description": "Catastrophic backtracking in URL parsing",
                        }
                    ],
                }
            ]
        })
        vulns = cve_scan.parse_pip_audit(sample)
        self.assertEqual(len(vulns), 1)
        self.assertEqual(vulns[0]["ecosystem"], "pypi")
        self.assertEqual(vulns[0]["severity"], "medium")
        self.assertEqual(vulns[0]["fixed_version"], "1.26.5")

    def test_parse_osv_scanner(self) -> None:
        sample = json.dumps({
            "results": [
                {
                    "packages": [
                        {
                            "package": {"name": "express", "version": "4.17.1", "ecosystem": "npm"},
                            "vulnerabilities": [
                                {
                                    "id": "CVE-2024-29041",
                                    "summary": "Open redirect in express",
                                    "database_specific": {"severity": "CRITICAL"},
                                    "affected": [
                                        {"ranges": [{"events": [{"introduced": "0"}, {"fixed": "4.19.2"}]}]}
                                    ],
                                }
                            ],
                        }
                    ]
                }
            ]
        })
        vulns = cve_scan.parse_osv_scanner(sample)
        self.assertEqual(len(vulns), 1)
        self.assertEqual(vulns[0]["id"], "CVE-2024-29041")
        self.assertEqual(vulns[0]["severity"], "critical")
        self.assertEqual(vulns[0]["fixed_version"], "4.19.2")
        self.assertEqual(vulns[0]["source"], "osv-scanner")

    def test_missing_binaries_graceful(self) -> None:
        (self.repo / "package-lock.json").write_text("{}", encoding="utf-8")
        (self.repo / "requirements.txt").write_text("requests==2.31.0\n", encoding="utf-8")
        with mock.patch.object(cve_scan.shutil, "which", return_value=None):
            report = cve_scan.scan_repo(self.repo, self.cache)
        self.assertEqual(report["scanners_run"], [])
        self.assertIn("npm", report["scanners_missing"])
        self.assertIn("pip-audit", report["scanners_missing"])
        self.assertEqual(report["summary"]["critical"], 0)
        self.assertFalse(report["cached"])

    def test_nonzero_exit_code_still_parses(self) -> None:
        (self.repo / "package-lock.json").write_text("{}", encoding="utf-8")
        npm_out = json.dumps({
            "vulnerabilities": {
                "minimist": {
                    "severity": "critical",
                    "range": "<1.2.6",
                    "fixAvailable": True,
                    "via": [{"cve": "CVE-2021-44906", "title": "Prototype Pollution", "severity": "critical"}],
                }
            }
        })
        with mock.patch.object(cve_scan.shutil, "which", side_effect=lambda b: "/usr/bin/npm" if b == "npm" else None):
            with mock.patch.object(cve_scan, "run_cmd", return_value=(1, npm_out, "")):
                report = cve_scan.scan_repo(self.repo, self.cache)
        self.assertEqual(report["scanners_run"], ["npm-audit"])
        self.assertEqual(report["summary"]["critical"], 1)
        self.assertEqual(report["vulnerabilities"][0]["id"], "CVE-2021-44906")

    def test_cache_hit_ttl_and_refresh(self) -> None:
        (self.repo / "requirements.txt").write_text("django==4.2.0\n", encoding="utf-8")
        t0 = dt.datetime(2026, 1, 1, 12, 0, 0, tzinfo=dt.timezone.utc)
        t_fresh = t0 + dt.timedelta(seconds=60)
        t_expired = t0 + dt.timedelta(seconds=90000)

        with mock.patch.object(cve_scan, "run_scanners", return_value=(["pip-audit"], [], [])) as mocked:
            r1 = cve_scan.scan_repo(self.repo, self.cache, ttl=86400, now=t0)
            self.assertFalse(r1["cached"])
            self.assertEqual(mocked.call_count, 1)

            # Cache hit within TTL
            r2 = cve_scan.scan_repo(self.repo, self.cache, ttl=86400, now=t_fresh)
            self.assertTrue(r2["cached"])
            self.assertEqual(mocked.call_count, 1)

            # --refresh forces rescan
            r3 = cve_scan.scan_repo(self.repo, self.cache, ttl=86400, refresh=True, now=t_fresh)
            self.assertFalse(r3["cached"])
            self.assertEqual(mocked.call_count, 2)

            # Expired TTL forces rescan
            r4 = cve_scan.scan_repo(self.repo, self.cache, ttl=86400, now=t_expired)
            self.assertFalse(r4["cached"])
            self.assertEqual(mocked.call_count, 3)

    def test_compact_cli_output(self) -> None:
        (self.repo / "package-lock.json").write_text("{}", encoding="utf-8")
        sample_vulns = [
            {
                "id": "CVE-2024-0001",
                "ecosystem": "npm",
                "package": "foo",
                "installed_version": "1.0.0",
                "fixed_version": "1.0.1",
                "severity": "critical",
                "cvss": 9.8,
                "summary": "Remote code execution",
                "source": "npm-audit",
            }
        ]
        buf = io.StringIO()
        with mock.patch.object(cve_scan, "run_scanners", return_value=(["npm-audit"], [], sample_vulns)):
            with redirect_stdout(buf):
                rc = cve_scan.main(["--repo", str(self.repo), "--cache-dir", str(self.cache), "--compact"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("CVE-SCAN repo=sample-repo", out)
        self.assertIn("critical=1", out)
        self.assertIn("[CRITICAL] CVE-2024-0001 npm:foo@1.0.0 fix:1.0.1 cvss:9.8", out)


if __name__ == "__main__":
    unittest.main()
