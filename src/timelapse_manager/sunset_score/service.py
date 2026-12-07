"""Run SunsetScore and apply its notification and retention decision."""

from __future__ import annotations

from pathlib import Path
import threading
from typing import TYPE_CHECKING

from timelapse_manager.errors import ProcessError, TaskError
from timelapse_manager.sunset_score.availability import (
    SunsetScoreAvailability,
    detect_sunset_score,
)
from timelapse_manager.sunset_score.cache import (
    CacheMismatchError,
    validate_score_inventory,
)
from timelapse_manager.sunset_score.decision import (
    apply_score_result,
    apply_unscored_result,
)
from timelapse_manager.sunset_score.jsonl_client import SunsetScoreJsonlClient
from timelapse_manager.sunset_score.models import SunsetScoreDecision
from timelapse_manager.sunset_score.score_file import (
    SCORE_FILENAME,
    ScoreFileError,
    read_score_file,
)
from timelapse_manager.sunset_score.streaming import StreamingScoreSession

if TYPE_CHECKING:
    from timelapse_manager.runtime import TaskRuntime


class SunsetScoreService:
    def __init__(
        self,
        runtime: TaskRuntime,
        command_value: str,
        interval: int,
        *,
        processing_enabled: bool,
    ):
        self.runtime = runtime
        self.interval = interval
        if processing_enabled:
            self.availability = detect_sunset_score(
                command_value,
                root=runtime.paths.root,
                env=runtime.dependency_paths.runtime_environment(),
            )
        else:
            self.availability = SunsetScoreAvailability(reason="任务未启用后期处理")
        self._session_lock = threading.Lock()
        self._session_sequence = 0
        self._client = None
        if self.availability.enabled:
            assert self.availability.version is not None
            self._client = SunsetScoreJsonlClient(
                runtime,
                self.availability.command,
                interval=interval,
                application_version=self.availability.version,
            )
        self._log_availability()

    @property
    def enabled(self) -> bool:
        return self.availability.enabled

    def start_stream(self, work_dir: Path, label: str) -> StreamingScoreSession | None:
        if not self.enabled or self._client is None:
            return None
        with self._session_lock:
            self._session_sequence += 1
            session_id = f"{self.runtime.task_id}-{self._session_sequence}"
        return StreamingScoreSession(self, self._client, session_id, work_dir, label)

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    def process(self, work_dir: Path, label: str) -> SunsetScoreDecision | None:
        if not self.enabled:
            return None
        hdr_dir = work_dir / "hdr_enfuse"
        if not hdr_dir.is_dir():
            return self.score_failed(work_dir, label, f"HDR 目录不存在：{hdr_dir}")
        self.runtime.set_phase("晚霞评分", f"{label}，目录 {hdr_dir}")

        score_path = hdr_dir / SCORE_FILENAME
        if score_path.exists():
            try:
                result = self._read_score(work_dir, label, cached=True)
            except (ScoreFileError, CacheMismatchError) as exc:
                self.runtime.log(f"晚霞评分缓存不可复用，将重新评分：{exc}")
            else:
                return result

        if hdr_dir.is_symlink():
            raise TaskError(f"HDR 目录不安全：{hdr_dir}")
        command = [
            *self.availability.command,
            str(hdr_dir),
            "--interval",
            str(self.interval),
        ]
        if score_path.exists():
            command.append("--force")
        try:
            child = self.runtime.spawn("sunsetscore", command, cwd=work_dir)
            code = self.runtime.wait_child(child)
        except ProcessError as exc:
            return self.score_failed(work_dir, label, str(exc))
        if code != 0:
            return self.score_failed(work_dir, label, f"SunsetScore 退出码为 {code}")
        return self.apply_score_file(work_dir, label, score_path)

    def apply_score_file(
        self, work_dir: Path, label: str, score_path: Path
    ) -> SunsetScoreDecision:
        expected = work_dir / "hdr_enfuse" / SCORE_FILENAME
        if score_path.expanduser().resolve() != expected.resolve():
            return self.score_failed(
                work_dir, label, f"SunsetScore 返回了意外评分文件路径：{score_path}"
            )
        try:
            return self._read_score(work_dir, label)
        except (ScoreFileError, CacheMismatchError) as exc:
            return apply_unscored_result(self.runtime, work_dir, label, str(exc))

    def score_failed(
        self, work_dir: Path, label: str, reason: str
    ) -> SunsetScoreDecision:
        from timelapse_manager.runtime import HardStopRequested

        if self.runtime.hard_stop.is_set():
            raise HardStopRequested
        self.runtime.log(f"晚霞评分异常：{label}；{reason}")
        try:
            return self._read_score(work_dir, label, cached=True)
        except (ScoreFileError, CacheMismatchError):
            return apply_unscored_result(self.runtime, work_dir, label, reason)

    def _read_score(
        self, work_dir: Path, label: str, *, cached: bool = False
    ) -> SunsetScoreDecision:
        hdr_dir = work_dir / "hdr_enfuse"
        score_path = hdr_dir / SCORE_FILENAME
        if hdr_dir.is_symlink() or score_path.is_symlink():
            raise TaskError(f"HDR 目录或评分文件不安全：{hdr_dir}")
        assert self.availability.version is not None
        result = read_score_file(score_path)
        highest_path = validate_score_inventory(
            result,
            hdr_dir,
            interval=self.interval,
            application_version=self.availability.version,
        )
        if cached:
            self.runtime.log(f"晚霞评分复用有效缓存：{score_path}")
        return apply_score_result(
            self.runtime, work_dir, label, hdr_dir, result, highest_path
        )

    def _log_availability(self) -> None:
        if self.enabled:
            command = self.availability.command[0]
            self.runtime.log(
                f"晚霞评分已自动启用：命令 {command}，版本 {self.availability.version}"
            )
        else:
            self.runtime.log(f"晚霞评分未启用：{self.availability.reason}")
