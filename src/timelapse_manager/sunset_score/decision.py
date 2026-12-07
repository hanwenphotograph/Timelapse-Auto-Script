"""Apply a stored sunset score to notifications and HDR retention."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from timelapse_manager.album_naming import label_unscored_album
from timelapse_manager.errors import TaskError
from timelapse_manager.maintenance import (
    mark_hdr_for_deletion,
    process_deferred_hdr_deletions,
)
from timelapse_manager.sunset_score.models import StoredScore, SunsetScoreDecision

if TYPE_CHECKING:
    from timelapse_manager.runtime import TaskRuntime


def apply_score_result(
    runtime: TaskRuntime,
    work_dir: Path,
    label: str,
    hdr_dir: Path,
    result: StoredScore,
    highest_path: Path,
) -> SunsetScoreDecision:
    retention_days = runtime.project["sunset_score"]["non_sunset_retention_days"]
    if result.has_sunset:
        action = "保留 hdr_enfuse"
    elif retention_days:
        action = f"标记 hdr_enfuse，保留 {retention_days} 天"
    else:
        action = "立即删除 hdr_enfuse"
    if result.failed_count:
        runtime.log(
            f"晚霞评分部分失败：{label}；沿用 {result.successful_count} 张成功评分"
            f"（失败 {result.failed_count} 张）"
        )
    summary = _summary(label, hdr_dir, result, action)
    runtime.log(summary)
    runtime.webhook.notify("sunset-score-result", summary)
    highest = result.highest
    runtime.webhook.notify_image_path(
        "sunset-score-image",
        (
            f"晚霞评分最高分照片：{label}；文件 {highest.photo}；"
            f"评分 {highest.score}/5；理由：{highest.reason}"
        ),
        highest_path,
        work_dir,
    )

    if result.has_sunset:
        runtime.log(f"检测到晚霞，保留 HDR 照片目录：{hdr_dir}")
    else:
        _apply_hdr_retention(runtime, hdr_dir, retention_days)
    return SunsetScoreDecision(result, highest_path, result.has_sunset, work_dir)


def apply_unscored_result(
    runtime: TaskRuntime, work_dir: Path, label: str, reason: str
) -> SunsetScoreDecision:
    try:
        work_dir = label_unscored_album(
            work_dir, {runtime.auto_root, runtime.paths.root}
        )
    except OSError as exc:
        raise TaskError(f"无法标记未评分相册 {work_dir}：{exc}") from exc
    message = f"晚霞评分无可用结果：{label}；{reason}；已标记 UNSCORED：{work_dir}"
    runtime.log(message)
    runtime.webhook.notify("sunset-score-result", message)
    hdr_dir = work_dir / "hdr_enfuse"
    if hdr_dir.exists() or hdr_dir.is_symlink():
        _apply_hdr_retention(
            runtime,
            hdr_dir,
            runtime.project["sunset_score"]["non_sunset_retention_days"],
        )
    return SunsetScoreDecision(None, None, False, work_dir)


def _apply_hdr_retention(runtime: TaskRuntime, hdr_dir: Path, days: int) -> None:
    try:
        marker = mark_hdr_for_deletion(hdr_dir)
    except (OSError, TaskError) as exc:
        raise TaskError(f"无法标记 HDR 目录 {hdr_dir}：{exc}") from exc
    if days == 0:
        process_deferred_hdr_deletions(hdr_dir, runtime.log, retention_days=0)
    else:
        runtime.log(f"已标记 HDR 照片目录延迟删除：{marker}；保留 {days} 天")


def _summary(label: str, hdr_dir: Path, result: StoredScore, action: str) -> str:
    ranges = (
        "-"
        if not result.sunset_ranges
        else "；".join(
            item.start_photo
            if item.start_photo == item.end_photo
            else f"{item.start_photo} 至 {item.end_photo}"
            for item in result.sunset_ranges
        )
    )
    return (
        f"晚霞评分结果：{label}；目录 {hdr_dir}；照片 {result.image_count} 张；"
        f"采样间隔 {result.interval}；采样 {result.sampled_count} 张"
        f"（成功 {result.successful_count}，失败 {result.failed_count}）；"
        f"平均分 {result.average_score:.2f}；最高分 {result.max_score}/5；"
        f"检测到晚霞：{'是' if result.has_sunset else '否'}；"
        f"晚霞区间：{ranges}；处理动作：{action}"
    )
