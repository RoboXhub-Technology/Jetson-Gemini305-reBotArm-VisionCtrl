#!/usr/bin/env python3
"""Install or run the Jetson desktop shortcut for low-speed palm following."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER_NAME = "rebot-low-speed-follow.desktop"


def desktop_directory() -> Path:
    xdg_user_dir = shutil.which("xdg-user-dir")
    if xdg_user_dir:
        result = subprocess.run(
            [xdg_user_dir, "DESKTOP"], capture_output=True, text=True, check=False
        )
        if result.returncode == 0 and result.stdout.strip():
            return Path(result.stdout.strip())
    return Path.home() / "Desktop"


def desktop_exec_arg(arg: str) -> str:
    # The Exec quoting layer is decoded after the desktop entry's string escapes.
    escaped = "".join("\\" + char if char in ('"', "\\", "$", "`") else char for char in arg)
    return '"' + escaped.replace("\\", "\\\\").replace("\n", "\\n").replace("%", "%%") + '"'


def install() -> None:
    folder = desktop_directory()
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / LAUNCHER_NAME
    entry = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        "Name=reBot 低速手掌跟随\n"
        "Comment=30 fps 无夹爪手势模式\n"
        f"Exec=/usr/bin/python3 -E {desktop_exec_arg(str(Path(__file__).resolve()))} run\n"
        "Icon=input-gaming\n"
        "Terminal=true\n"
    )
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=folder, delete=False) as temp:
        staged = Path(temp.name)
        try:
            temp.write(entry)
            temp.close()
            staged.chmod(0o755)
            staged.replace(destination)
        finally:
            staged.unlink(missing_ok=True)

    print(f"已安装桌面启动器：{destination}")
    gio = shutil.which("gio")
    if not gio or subprocess.run(
        [gio, "set", str(destination), "metadata::trusted", "true"],
        capture_output=True,
        check=False,
    ).returncode != 0:
        print("如果图标显示为文件，请在桌面右键选择“允许启动”。")


def run() -> None:
    if not sys.stdin.isatty():
        raise RuntimeError("请从桌面图标或交互式终端启动，以便使用 g / q 控制。")

    python = ROOT / ".venv" / "bin" / "python"
    if not python.is_file() or not os.access(python, os.X_OK):
        raise RuntimeError("未找到主控环境，请先执行 ./tools/setup_env.sh --orin-nano。")

    home_path = ROOT / "config" / "home_pose.json"
    home = json.loads(home_path.read_text(encoding="utf-8")) if home_path.is_file() else {}
    if not isinstance(home, dict) or "home_joint_pos" not in home or home.get("calibrated") is False:
        raise RuntimeError("请先使用 tools/teach_home.py 保存实机 HOME，再启动桌面跟随。")

    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("LD_LIBRARY_PATH", None)
    env["CONTROL_PYTHON"] = str(python)
    launch = ROOT / "tools" / "run_orin_nano.sh"
    args = [
        "/bin/bash", str(launch),
        "--grasp-cfg", str(ROOT / "config" / "grasp_follow_only.yaml"),
        "--detect-stride", "2",
        "--gain", "1.5",
        "--max-vel", "0.15",
    ]
    print("机械臂将先移动到 HOME。到位后按 g 开始或暂停跟随，按 q 退出并等待回零。", flush=True)
    # Replace the launcher process so terminal signals reach the existing shutdown logic.
    os.execve(args[0], args, env)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "run"))
    if parser.parse_args().action == "install":
        install()
        return 0
    try:
        run()
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"启动失败：{exc}", file=sys.stderr)
        if sys.stdin.isatty():
            input("按回车关闭窗口。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
