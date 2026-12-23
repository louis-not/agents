#!/usr/bin/env python3
"""Unit tests for sync-opencode-agents.py. No live opencode binary required.

Run:
    python3 -m unittest discover -s scripts -p 'test_sync_opencode.py'
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT_PATH = Path(__file__).resolve().parent / "sync-opencode-agents.py"
REPO_ROOT = SCRIPT_PATH.parent.parent
SPEC = importlib.util.spec_from_file_location("sync_opencode_agents", SCRIPT_PATH)
assert SPEC and SPEC.loader
sync_mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sync_mod)

SAMPLE_LIVE_MODELS = [
    "opencode/deepseek-v4.1-flash-free",
    "opencode/big-pickle",
    "pecutopus/pecut/claude-haiku-5.5",
    "pecutopus/pecut/claude-sonnet-5.5",
    "pecutopus/pecut/claude-opus-5.5",
]


def _mock_opencode_run(models: list[str] | None = None, returncode: int = 0, stderr: str = ""):
    stdout = "\n".join(models or []) + ("\n" if models else "")
    return subprocess.CompletedProcess(
        args=["opencode", "models"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


def _extract_skill_rules(agent_md: str) -> list[tuple[str, str]]:
    """Return list of `(resource, effect)` tuples for `action: skill` rules in order."""
    lines = agent_md.splitlines()
    rules: list[tuple[str, str]] = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == "- action: skill":
            res = lines[i + 1].strip().split("resource:", 1)[1].strip().strip('"')
            eff = lines[i + 2].strip().split("effect:", 1)[1].strip()
            rules.append((res, eff))
            i += 3
            continue
        i += 1
    return rules


class TestModelValidationAndDiscovery(unittest.TestCase):
    def test_valid_model_formats(self) -> None:
        valid = [
            "opencode/deepseek-v4.1-flash-free",
            "opencode/deepseek-v4.1-flash-free#high",
            "pecutopus/pecut/claude-sonnet-5.5",
            "pecutopus/pecut/claude-sonnet-5.5#thinking",
            "anthropic/claude-3.7-sonnet",
        ]
        for model in valid:
            self.assertEqual(sync_mod.validate_model_format(model), model)

    def test_invalid_model_formats(self) -> None:
        invalid = [
            "",
            "sonnet",
            "/missing-provider",
            "provider/",
            "provider/#variant",
            "provider/model#",
            "provider/model#a#b",
            "provider/model with space",
            "provider with space/model",
        ]
        for bad in invalid:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    sync_mod.validate_model_format(bad)

    def test_discover_opencode_models_success(self) -> None:
        with mock.patch.object(
            sync_mod.subprocess,
            "run",
            return_value=_mock_opencode_run(SAMPLE_LIVE_MODELS + ["", "opencode/big-pickle"]),
        ):
            models, warning = sync_mod.discover_opencode_models()
        self.assertIsNone(warning)
        self.assertEqual(models, SAMPLE_LIVE_MODELS)

    def test_discover_opencode_models_missing_binary(self) -> None:
        with mock.patch.object(sync_mod.subprocess, "run", side_effect=FileNotFoundError("nope")):
            models, warning = sync_mod.discover_opencode_models()
        self.assertIsNone(models)
        self.assertIsNotNone(warning)
        self.assertIn("not found", warning or "")

    def test_discover_opencode_models_nonzero_exit(self) -> None:
        with mock.patch.object(
            sync_mod.subprocess,
            "run",
            return_value=_mock_opencode_run([], returncode=1, stderr="boom"),
        ):
            models, warning = sync_mod.discover_opencode_models()
        self.assertIsNone(models)
        self.assertIn("exited with status 1", warning or "")

    def test_unknown_model_rejected_and_escape_hatch(self) -> None:
        # Known base with #variant passes
        self.assertEqual(
            sync_mod.validate_model_reference(
                "opencode/deepseek-v4.1-flash-free#high",
                SAMPLE_LIVE_MODELS,
                allow_unknown=False,
            ),
            "opencode/deepseek-v4.1-flash-free#high",
        )
        # Unknown model rejected
        with self.assertRaises(ValueError) as ctx:
            sync_mod.validate_model_reference(
                "fake/does-not-exist",
                SAMPLE_LIVE_MODELS,
                allow_unknown=False,
            )
        self.assertIn("--allow-unknown-models", str(ctx.exception))

        # Escape hatch allows unknown model with valid format
        self.assertEqual(
            sync_mod.validate_model_reference(
                "fake/does-not-exist#fast",
                SAMPLE_LIVE_MODELS,
                allow_unknown=True,
            ),
            "fake/does-not-exist#fast",
        )
        # Escape hatch still rejects malformed model strings
        with self.assertRaises(ValueError):
            sync_mod.validate_model_reference("not-a-model", SAMPLE_LIVE_MODELS, allow_unknown=True)


class TestPersistentConfigAndPrecedence(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cfg_path = self.root / "agents-models.json"
        self.dst_dir = self.root / "agents"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_set_model_persist_and_clear(self) -> None:
        with mock.patch.object(
            sync_mod.subprocess, "run", return_value=_mock_opencode_run(SAMPLE_LIVE_MODELS)
        ):
            out = io.StringIO()
            with redirect_stdout(out):
                sync_mod.main(
                    [
                        "--src",
                        str(REPO_ROOT / "agents"),
                        "--models-config",
                        str(self.cfg_path),
                        "--set-model",
                        "sonnet=pecutopus/pecut/claude-sonnet-5.5#high",
                        "--set-model",
                        "tester=opencode/deepseek-v4.1-flash-free",
                    ]
                )

        saved = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["tiers"]["sonnet"], "pecutopus/pecut/claude-sonnet-5.5#high")
        self.assertEqual(saved["tiers"]["haiku"], "")
        self.assertEqual(saved["agents"]["tester"], "opencode/deepseek-v4.1-flash-free")

        # Clear both with key=
        out = io.StringIO()
        with redirect_stdout(out):
            sync_mod.main(
                [
                    "--src",
                    str(REPO_ROOT / "agents"),
                    "--models-config",
                    str(self.cfg_path),
                    "--set-model",
                    "sonnet=",
                    "--set-model",
                    "tester=",
                ]
            )
        saved_after = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(saved_after["tiers"]["sonnet"], "")
        self.assertEqual(saved_after["agents"], {})

    def test_set_model_rejects_unknown_model_and_unknown_key(self) -> None:
        with mock.patch.object(
            sync_mod.subprocess, "run", return_value=_mock_opencode_run(SAMPLE_LIVE_MODELS)
        ):
            with self.assertRaises(ValueError):
                sync_mod.main(
                    [
                        "--src",
                        str(REPO_ROOT / "agents"),
                        "--models-config",
                        str(self.cfg_path),
                        "--set-model",
                        "sonnet=bogus/model-999",
                    ]
                )
            with self.assertRaises(ValueError):
                sync_mod.main(
                    [
                        "--src",
                        str(REPO_ROOT / "agents"),
                        "--models-config",
                        str(self.cfg_path),
                        "--set-model",
                        "nonexistent-role=opencode/big-pickle",
                    ]
                )

    def test_resolution_precedence(self) -> None:
        config = {
            "tiers": {
                "haiku": "pecutopus/pecut/claude-haiku-5.5",
                "sonnet": "pecutopus/pecut/claude-sonnet-5.5",
                "opus": "",
            },
            "agents": {
                "software-developer": "opencode/big-pickle",
            },
        }
        # 1. Per-agent override beats tier config
        model, src = sync_mod.resolve_role_model(
            "software-developer",
            "sonnet",
            cli_tiers={},
            env_tiers={},
            config=config,
        )
        self.assertEqual((model, src), ("opencode/big-pickle", "agent"))

        # 2. Tier config used when no agent override
        model, src = sync_mod.resolve_role_model(
            "data-analyst",
            "sonnet",
            cli_tiers={},
            env_tiers={},
            config=config,
        )
        self.assertEqual((model, src), ("pecutopus/pecut/claude-sonnet-5.5", "tier"))

        # 3. Env var overrides agent and tier config
        model, src = sync_mod.resolve_role_model(
            "software-developer",
            "sonnet",
            cli_tiers={},
            env_tiers={"sonnet": "opencode/deepseek-v4.1-flash-free"},
            config=config,
        )
        self.assertEqual((model, src), ("opencode/deepseek-v4.1-flash-free", "env"))

        # 4. CLI flag overrides env var
        model, src = sync_mod.resolve_role_model(
            "software-developer",
            "sonnet",
            cli_tiers={"sonnet": "pecutopus/pecut/claude-opus-5.5"},
            env_tiers={"sonnet": "opencode/deepseek-v4.1-flash-free"},
            config=config,
        )
        self.assertEqual((model, src), ("pecutopus/pecut/claude-opus-5.5", "cli"))

        # 5. Unset tier inherits parent (None)
        model, src = sync_mod.resolve_role_model(
            "reviewer",
            "opus",
            cli_tiers={},
            env_tiers={},
            config=config,
        )
        self.assertEqual((model, src), (None, "inherit"))


class TestGeneratedAgentsAndSkillPermissions(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.dst_dir = self.root / "opencode" / "agents"
        self.cfg_path = self.root / "opencode" / "agents-models.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_generated_yaml_permissions_and_no_preloaded_banner(self) -> None:
        sync_mod.save_models_config(
            self.cfg_path,
            {
                "tiers": {
                    "haiku": "",
                    "sonnet": "pecutopus/pecut/claude-sonnet-5.5",
                    "opus": "",
                },
                "agents": {
                    "tester": "opencode/deepseek-v4.1-flash-free#high",
                },
            },
        )
        all_roles = sync_mod.discover_repo_roles(REPO_ROOT / "agents")
        with mock.patch.object(
            sync_mod.subprocess, "run", return_value=_mock_opencode_run(SAMPLE_LIVE_MODELS)
        ), mock.patch.dict(os.environ, {}, clear=False):
            for env_key in sync_mod.TIER_ENV.values():
                os.environ.pop(env_key, None)
            out = io.StringIO()
            with redirect_stdout(out):
                sync_mod.main(
                    [
                        "--src",
                        str(REPO_ROOT / "agents"),
                        "--dst",
                        str(self.dst_dir),
                        "--models-config",
                        str(self.cfg_path),
                        "--roles",
                        *all_roles,
                    ]
                )

        expected_skills = {
            "head-orchestrator": ["backlog-delegation", "code-standards-gate", "parallel-build"],
            "tester": ["code-standards-gate", "e2e-verify", "executor-base"],
            "risk-auditor": ["merge-risk-gate"],
            "embedded-firmware-engineer": ["executor-base", "hardware-review"],
            "controls-engineer": ["executor-base", "hardware-review"],
            "comms-integration-engineer": ["executor-base", "hardware-review"],
            "hil-test-engineer": ["executor-base", "hardware-review"],
            "data-analyst": ["executor-base", "marketing-strategy"],
            "checker": [],
            "reviewer": [],
            "troubleshooter": [],
            "software-developer": ["executor-base"],
            "database-administrator": ["executor-base"],
            "memories-writer": ["executor-base"],
            "ui-designer": ["executor-base"],
            "ux-designer": ["executor-base"],
        }

        for role, skills in expected_skills.items():
            with self.subTest(role=role):
                text = (self.dst_dir / f"{role}.md").read_text(encoding="utf-8")
                self.assertIn("mode: subagent\n", text)
                self.assertNotIn("Preloaded role skills:", text)
                self.assertIn('  - action: question\n    resource: "*"\n    effect: deny', text)

                # Read-only rules
                if role in sync_mod.READ_ONLY_ROLES:
                    self.assertIn('  - action: edit\n    resource: "*"\n    effect: deny', text)
                else:
                    self.assertNotIn("  - action: edit\n", text)

                # Delegation rules
                if role in sync_mod.DELEGATING_ROLES:
                    self.assertNotIn("  - action: subagent\n", text)
                else:
                    self.assertIn('  - action: subagent\n    resource: "*"\n    effect: deny', text)

                # Skill rules: deny * first, then exact sorted allow list
                skill_rules = _extract_skill_rules(text)
                expected_rules = [("*", "deny")] + [(s, "allow") for s in skills]
                self.assertEqual(skill_rules, expected_rules)

        # Verify model mapping vs inherit
        sw = (self.dst_dir / "software-developer.md").read_text(encoding="utf-8")
        self.assertIn("model: pecutopus/pecut/claude-sonnet-5.5\n", sw)

        tester = (self.dst_dir / "tester.md").read_text(encoding="utf-8")
        self.assertIn("model: opencode/deepseek-v4.1-flash-free#high\n", tester)

        reviewer = (self.dst_dir / "reviewer.md").read_text(encoding="utf-8")
        self.assertNotIn("\nmodel: ", reviewer)

    def test_custom_skills_override_in_config_and_missing_skill_filtered(self) -> None:
        sync_mod.save_models_config(
            self.cfg_path,
            {
                "tiers": {"haiku": "", "sonnet": "", "opus": ""},
                "agents": {},
                "skills": {
                    "reviewer": ["code-standards-gate", "does-not-exist-skill"],
                },
            },
        )
        out = io.StringIO()
        with redirect_stdout(out):
            sync_mod.main(
                [
                    "--src",
                    str(REPO_ROOT / "agents"),
                    "--dst",
                    str(self.dst_dir),
                    "--models-config",
                    str(self.cfg_path),
                    "--roles",
                    "reviewer",
                ]
            )
        text = (self.dst_dir / "reviewer.md").read_text(encoding="utf-8")
        self.assertEqual(
            _extract_skill_rules(text),
            [("*", "deny"), ("code-standards-gate", "allow")],
        )

    def test_list_models_output_format(self) -> None:
        sync_mod.save_models_config(
            self.cfg_path,
            {
                "tiers": {
                    "haiku": "",
                    "sonnet": "pecutopus/pecut/claude-sonnet-5.5",
                    "opus": "",
                },
                "agents": {
                    "tester": "opencode/big-pickle",
                },
            },
        )
        out = io.StringIO()
        with mock.patch.object(
            sync_mod.subprocess, "run", return_value=_mock_opencode_run(SAMPLE_LIVE_MODELS)
        ), mock.patch.dict(os.environ, {}, clear=False), redirect_stdout(out):
            for env_key in sync_mod.TIER_ENV.values():
                os.environ.pop(env_key, None)
            sync_mod.main(
                [
                    "--src",
                    str(REPO_ROOT / "agents"),
                    "--models-config",
                    str(self.cfg_path),
                    "--list-models",
                ]
            )
        output = out.getvalue()
        self.assertIn("Available OpenCode models:", output)
        self.assertIn("[opencode]", output)
        self.assertIn("[pecutopus]", output)
        self.assertIn("pecutopus/pecut/claude-sonnet-5.5", output)
        self.assertIn("Tier mappings", output)
        self.assertIn("(inherit)", output)
        self.assertIn("Resolved agent assignments:", output)
        self.assertIn("tester", output)
        self.assertIn("opencode/big-pickle", output)

    def test_configure_models_interactive(self) -> None:
        # Select #3 for haiku, search '/sonnet' then pick #1 for sonnet, '-' to inherit opus
        inputs = iter(["3", "/sonnet", "1", "-"])
        out = io.StringIO()
        with mock.patch.object(
            sync_mod.subprocess, "run", return_value=_mock_opencode_run(SAMPLE_LIVE_MODELS)
        ), mock.patch("builtins.input", side_effect=lambda _prompt="": next(inputs)), redirect_stdout(out):
            sync_mod.main(
                [
                    "--src",
                    str(REPO_ROOT / "agents"),
                    "--models-config",
                    str(self.cfg_path),
                    "--configure-models",
                ]
            )
        saved = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["tiers"]["haiku"], "pecutopus/pecut/claude-haiku-5.5")
        self.assertEqual(saved["tiers"]["sonnet"], "pecutopus/pecut/claude-sonnet-5.5")
        self.assertEqual(saved["tiers"]["opus"], "")

    def test_missing_opencode_binary_warns_and_allows_sync(self) -> None:
        sync_mod.save_models_config(
            self.cfg_path,
            {
                "tiers": {"haiku": "", "sonnet": "custom/model-1", "opus": ""},
                "agents": {},
            },
        )
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(
            sync_mod.subprocess, "run", side_effect=FileNotFoundError("no opencode")
        ), redirect_stdout(out), redirect_stderr(err):
            sync_mod.main(
                [
                    "--src",
                    str(REPO_ROOT / "agents"),
                    "--dst",
                    str(self.dst_dir),
                    "--models-config",
                    str(self.cfg_path),
                    "--roles",
                    "software-developer",
                ]
            )
        self.assertIn("Warning: could not fetch models", err.getvalue())
        sw = (self.dst_dir / "software-developer.md").read_text(encoding="utf-8")
        self.assertIn("model: custom/model-1\n", sw)


if __name__ == "__main__":
    unittest.main()
