# Timelapse Manager

[English](README.md) | [简体中文](README_CN.md)

![Timelapse Manager runtime overview](docs/images/timelapse-manager-overview.png)

Timelapse Manager is a cross-platform GUI and CLI for scheduling, running, and monitoring timelapse capture workflows. It connects Camera Timelapse Controller, Bracketlapse, optional SunsetScore analysis, and notifications in one persistent task manager.

Closing the GUI does not stop background tasks. Reopen it at any time to inspect progress, logs, and processes.

The sidebar shows camera connection status, detected models and ports, and the last check time. A check runs when the GUI opens; click **Refresh camera** (刷新相机) or the page's **Refresh** button to check again. Detection runs in the background without taking photos. Missing detection dependencies, detection errors, and disconnected cameras are shown separately.

Active tasks cannot share a work directory or overlap capture schedules. During capture and processing, the manager checks free space on the volumes that hold task data every five seconds. It warns below the configured threshold and stops child processes below 1 GiB to preserve original photos. Restart manually after freeing space.

## Main Features

- Create manual, one-time scheduled, recurring, or continuous capture tasks.
- Monitor task status, progress, logs, worker processes, and child tools.
- Run capture and post-processing as restartable background workflows.
- Configure capture, photo processing time, runtime options, and Webhook through validated GUI forms.
- Process photos immediately or collect downloaded material for a custom daily start time.
- Inspect and install supported workflow dependencies.
- Send optional WeCom text and image notifications.

## Run the Project

### Requirements

- Python 3.10 or newer.
- Tk support in the selected Python installation.
- Camera Timelapse Controller for real capture.
- Bracketlapse 0.4.1 or newer when post-processing is enabled.

The GUI can start before the external workflow tools are installed. Use **包管理 (Package Management)** after startup to inspect or install supported dependencies. Every workflow dependency is downloaded to `.timelapse/dependencies/` inside the application directory and executed from that private tree. The manager never falls back to commands from the global `PATH`, Homebrew, `pipx`, or user package directories; only basic operating-system utilities remain visible to child processes.

The package page displays the private installation path. For owned CLI dependencies that expose public build metadata, it also shows the installed version, source branch, and UTC build time. Camera Timelapse Controller, Bracketlapse, and SunsetScore updates provide a remote-branch menu; their primary defaults are `main`, `master`, and `main`, respectively.

### Download

```bash
git clone https://github.com/hanwenphotograph/Timelapse-Auto-Script.git
cd Timelapse-Auto-Script
```

Downloading and extracting the repository ZIP also works.

### macOS

Double-click `start_gui.command`. It selects or creates a virtual environment, installs missing Python packages, checks Tk, and starts the GUI with the `TL` Dock icon.

### Windows

Double-click `start_gui.bat`. It performs the same environment and package checks before starting the GUI.

### Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python timelapse.py gui
```

On Debian or Ubuntu, install Tk first when needed:

```bash
sudo apt install python3-tk
```

If you use a packaged Release build, open `TimelapseManager.app` on macOS or the `TimelapseManager` executable on Windows and Linux.

## First Use

1. Open **包管理 (Package Management)** and check Camera Timelapse Controller and Bracketlapse.
2. Open **配置中心 (Configuration)** to review capture times, output location, and external commands.
3. Open **任务管理 (Task Management)**, select **新建任务 (New Task)**, enter a name, and choose a preset.
4. Use **运行总览 (Runtime Overview)**, **进程监控 (Process Monitoring)**, and **运行日志 (Logs)** to follow the task.
5. Use the task actions to finish gracefully, finish after the current round, or stop immediately.

| Preset | Use it for |
| --- | --- |
| `scheduled_once` | The next configured morning or dusk window. |
| `scheduled_loop` | A new morning or dusk task after every completed round. |
| `eternal` | Continuous capture with batched archive and processing. |
| `manual` | A specific directory, date, time range, and interval. |

Manual tasks open the YAML editor before they can start. Scheduled and eternal tasks start in the background after creation.

## Useful Commands

```bash
python timelapse.py init          # create configuration files
python timelapse.py self-test     # check Python and external tools
python timelapse.py gui           # open the GUI
python timelapse.py task list     # list tasks
python timelapse.py process list  # list managed processes
```

Run `python timelapse.py --help` or add `--help` after a subcommand for the complete CLI reference.

## Optional Features

### WeCom Webhook

Open **配置中心 (Configuration)**, select **Webhook**, and provide a bot URL plus WeCom-compatible templates:

```yaml
enabled: false
url: https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=YOUR_KEY
body: '{"msgtype":"text","text":{"content":"__CONTENT__"}}'
push_image: true
image_body: '{"msgtype":"image","image":{"base64":"__IMGBASE64__","md5":"__IMGMD5__"}}'
```

Use **测试文本和图片 (Test Text and Image)** to validate and save the form, then send both test messages. Testing works even while regular notifications are disabled.

### SunsetScore

SunsetScore 0.12.0 or newer samples processed photos for sunset glow. If some samples fail, the manager uses the successful scores. It retains `hdr_enfuse` when it detects sunset glow. With no usable scores, it adds `-UNSCORED` to the batch folder and follows the same retention rule as a batch with no sunset glow. The `sunset_score.non_sunset_retention_days` setting defaults to `0`, which deletes `hdr_enfuse` immediately after video export and the scoring notification. The setting also applies to directories already marked for deletion, counting from when they were marked. Install the CLI and prepare its resources from **包管理 (Package Management)**. Its Python package, inference runtime, models, and cache all stay under `.timelapse/dependencies/`.

After a managed date/time album receives a positive result, its time directory and outer date directory gain an `-Sx` suffix using the maximum sunset score. For example, score 3 renames `1900-01-01/0300-0900/` to `1900-01-01-S3/0300-0900-S3/`. When one date contains multiple positive albums, the date suffix uses the highest child score.

Capture and post-processing use the public dependency protocols. Bracketlapse 0.4.1 or newer stays in one standby process and accepts only stable, complete final-name groups such as `0001_01.jpg` through member `N`, encoded with at least two digits; temporary `captXXXX.jpg` files and incomplete groups are ignored. `processing.group_size` defines `N` for a task and falls back to `eternal.images_per_group` when omitted. If standby exits during capture, the manager keeps the camera running and performs an overwrite recovery pass from the final photos after capture finishes. Bracketlapse emits `hdr_ready` events and exact FFmpeg frame progress. The manager forwards HDR events to one SunsetScore 0.12.0 or newer JSONL service, which owns directory scanning, sampling, aggregation, score-file writing, and one task-scoped model reused across all frames and eternal batches. Deflicker and video export finish after HDR production, while scoring can continue in parallel. The manager does not inspect either dependency's internal Python environment or implementation.

### Appearance

Use the control at the bottom of the sidebar to choose system, light, or dark appearance.

## Configuration Reference

The GUI creates `config/auto_timelapse.yaml` and `config/webhook.yaml` automatically. Example files are available beside them.

### Photo processing time

In **Configuration → Project → Photo processing time (照片处理时间)**, choose **Immediate (即时)** to keep live processing, or **Custom time (自定义时间)** and enter a daily start such as `00:00`. Times use the host computer's local timezone.

Custom time downloads and preserves originals without starting HDR processing, scoring, video export, or cleanup. Finite captures create separate `processing` tasks visible in the task list, so recurring capture chains can continue. A detached dispatcher processes eligible jobs serially even when the GUI closes. Continuous capture keeps archiving batches and processes its durable queue at the daily start. Material arriving after a start waits until the next day; an overdue queue resumes when the program reopens after downtime. The computer must be running and awake to process photos.

Changing the daily start applies to pending queues; changing to Immediate releases pending jobs. Capture mode changes take effect on the next capture task. Failed processing preserves originals and remains visible for manual restart. Delete an idle processing task to cancel its queued work without deleting the photos. Queues do not force processing when you request a graceful capture finish.

| Project/task field | Meaning |
| --- | --- |
| `schema_version` | Configuration format version; normally leave it unchanged. |
| `auto_root` | Base directory for scheduled and continuous output. |
| `capture_interval_seconds` | Default delay between capture groups. |
| `watch_quiet_seconds` | Quiet interval used by Bracketlapse standby before final deflicker and video export. |
| `disk_space_warning_threshold_gb` | Free-space warning threshold; `0` disables it. |
| `photo_processing.mode` | `immediate` (default) or `scheduled` for a custom daily start. |
| `photo_processing.start_at` | Daily processing start in local `HH:MM`, default `00:00`. |
| `morning.start_at` / `morning.end_at` | Morning scheduling window. |
| `dusk.start_at` / `dusk.end_at` | Dusk scheduling window. |
| `commands.camera` | Camera Timelapse Controller private command name or application-local path. |
| `commands.bracketlapse` | Primary private Bracketlapse command. |
| `commands.bracketlapse_fallback` | Private fallback spelling or application-local path for Bracketlapse. |
| `commands.sunsetscore` | SunsetScore private command name or application-local path. |
| `sunset_score.interval` | Score every Nth processed photo. |
| `sunset_score.non_sunset_retention_days` | Days to keep HDR photos in batches with no detected sunset glow or no usable scores. Use a non-negative integer. The default is `0` (delete immediately). |
| `runtime.state_dir` / `runtime.tasks_dir` | Runtime state and task-definition locations. |
| `runtime.poll_interval_seconds` | Worker control polling interval. |
| `runtime.startup_probe_seconds` | Time allowed for a new worker to report startup. |
| `runtime.stop_timeout_seconds` | Graceful stop timeout before forced termination. |
| `runtime.retry_delay_seconds` | Delay before a failed recurring task retries. |
| `runtime.max_retry_attempts` | Maximum consecutive retries before a recurring chain stops. |
| `runtime.task_history_retention_days` | Retention for completed recurring-task history. |
| `eternal.batch_groups` | Complete exposure groups per continuous batch. |
| `eternal.images_per_group` | Expected exposures in each group. |
| `eternal.queue_poll_seconds` | Continuous queue polling interval. |
| `eternal.archive_retry_seconds` | Delay before an archive operation retries. |
| `processing.group_size` | Exposures required in each final-name group for this task; defaults to `eternal.images_per_group`. |

| Webhook field | Meaning |
| --- | --- |
| `enabled` | Enable normal task notifications. |
| `url` | WeCom bot webhook URL. |
| `body` | Text JSON template containing `__CONTENT__`. |
| `push_image` | Send task images after text notifications. |
| `image_body` | Image JSON template containing `__IMGBASE64__` and `__IMGMD5__`. |

## Data and Safety

- Task definitions are stored in `config/tasks/`.
- Runtime state and logs are stored in `.timelapse/tasks/`.
- Workflow executables, Python, Homebrew bottles, caches, and SunsetScore resources are stored in `.timelapse/dependencies/`.
- Deleting task metadata does not delete captured photos or videos.
- Cleanup rules can remove unreserved content from a task working directory. SunsetScore retention applies to `hdr_enfuse` in batches with no detected sunset glow or no usable scores. Test the workflow with sample material first.
- Failed finite tasks preserve their captured source photos for recovery, even when failure cleanup was requested.

## Development

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python scripts/build_debug.py
python scripts/build_release.py
```

## Application Icon

<p align="center">
  <img src="src/timelapse_manager/assets/timelapse-manager.png" alt="Timelapse Manager TL application icon" width="128" height="128">
</p>
