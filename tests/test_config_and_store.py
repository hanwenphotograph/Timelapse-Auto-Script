from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from timelapse_manager.config import ConfigManager
from timelapse_manager.errors import ConfigError
from timelapse_manager.paths import AppPaths
from timelapse_manager.presets import PRESET_DESCRIPTIONS
from timelapse_manager.service import ManagerService
from timelapse_manager.task_store import TaskStore


class ConfigAndStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.manager = ConfigManager(AppPaths.discover(self.root))
        self.manager.ensure()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_defaults_are_valid_and_cross_platform(self) -> None:
        loaded = self.manager.load()
        self.assertEqual(loaded.project["schema_version"], 1)
        self.assertTrue(loaded.auto_root.is_absolute())
        self.assertEqual(loaded.project["commands"]["sunsetscore"], "sunsetscore")
        self.assertEqual(loaded.project["sunset_score"]["interval"], 10)
        self.assertEqual(loaded.project["sunset_score"]["non_sunset_retention_days"], 0)
        self.assertEqual(loaded.webhook["enabled"], False)

    def test_invalid_sunset_score_interval_is_rejected(self) -> None:
        text = self.manager.read_text("project").replace("interval: 10", "interval: 0")
        with self.assertRaisesRegex(ConfigError, "sunset_score.interval"):
            self.manager.save_text("project", text)

    def test_non_sunset_retention_defaults_for_old_configs_and_validates_days(
        self,
    ) -> None:
        text = self.manager.read_text("project")
        old_config = text.replace("  non_sunset_retention_days: 0\n", "")
        self.manager.save_text("project", old_config)
        self.assertEqual(
            self.manager.load().project["sunset_score"]["non_sunset_retention_days"], 0
        )
        for value in ("-1", "1.5", "true", "'3'"):
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(
                    ConfigError, "sunset_score.non_sunset_retention_days"
                ),
            ):
                self.manager.save_text(
                    "project",
                    text.replace(
                        "non_sunset_retention_days: 0",
                        f"non_sunset_retention_days: {value}",
                    ),
                )

    def test_project_yaml_roundtrip(self) -> None:
        text = self.manager.read_text("project").replace(
            "capture_interval_seconds: 6", "capture_interval_seconds: 8"
        )
        self.manager.save_text("project", text)
        self.assertEqual(self.manager.load().project["capture_interval_seconds"], 8)

    def test_invalid_schedule_is_rejected(self) -> None:
        text = self.manager.read_text("project").replace(
            "start_at: '16:00'", "start_at: '08:00'"
        )
        with self.assertRaises(ConfigError):
            self.manager.save_text("project", text)

    def test_presets_create_expected_execution_modes(self) -> None:
        store = TaskStore(self.manager.load())
        expected = {
            "scheduled_once": "manual",
            "scheduled_loop": "manual",
            "manual": "manual",
            "eternal": "eternal",
        }
        for preset in PRESET_DESCRIPTIONS:
            task = store.create(preset, preset)
            self.assertEqual(store.load(task["id"])["preset"], expected[preset])
            if preset.startswith("scheduled_"):
                self.assertNotIn("null", store.read_text(task["id"]))
        self.assertEqual(len(store.list_definitions()), len(PRESET_DESCRIPTIONS))

    def test_reconcile_does_not_overwrite_newer_terminal_state(self) -> None:
        store = TaskStore(self.manager.load())
        task = store.create("竞态回归测试", "scheduled_once")
        active = store.default_state(task["id"])
        active.update(
            {
                "status": "running",
                "runner_pid": 12345,
                "runner_created_at": 67890.0,
            }
        )
        store.write_state(task["id"], active)

        def finish_while_reconciling(*_args: object) -> bool:
            terminal = store.read_state(task["id"])
            terminal.update(
                {
                    "status": "completed",
                    "phase": "任务已完成",
                    "runner_pid": None,
                    "runner_created_at": None,
                }
            )
            store.write_state(task["id"], terminal)
            return False

        with patch(
            "timelapse_manager.task_store.process_matches",
            side_effect=finish_while_reconciling,
        ):
            reconciled = store.read_state(task["id"], reconcile=True)

        self.assertEqual(reconciled["status"], "completed")
        self.assertEqual(store.read_state(task["id"])["status"], "completed")

    def test_startup_control_waits_for_runner_before_changing_status(self) -> None:
        service = ManagerService(self.root)
        task = service.create_task("启动期控制测试", "scheduled_once")
        state = service.store.default_state(task["id"])
        state["status"] = "starting"
        service.store.write_state(task["id"], state)

        requested = service.request(task["id"], "finish_after_current")

        self.assertEqual(requested["status"], "starting")
        self.assertEqual(
            service.store.read_state(task["id"], reconcile=True)["status"],
            "starting",
        )
        self.assertEqual(
            [item["action"] for item in service.store.pop_controls(task["id"])],
            ["finish_after_current"],
        )


if __name__ == "__main__":
    unittest.main()
