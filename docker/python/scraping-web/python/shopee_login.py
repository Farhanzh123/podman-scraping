import os
import subprocess


def launch_chrome_for_login():
    ssh_config = os.getenv("FEDORA_SSH_CONFIG", "/root/.ssh/config")
    ssh_alias = os.getenv("FEDORA_SSH_ALIAS", "chrome-host")

    remote_script = """
WAYLAND_SOCKET=$(ls /run/user/$(id -u)/wayland-* 2>/dev/null | grep -v '\\.lock$' | head -n 1 | xargs basename)
echo "Wayland socket: $WAYLAND_SOCKET"

WAYLAND_DISPLAY="$WAYLAND_SOCKET" \\
XDG_RUNTIME_DIR="/run/user/$(id -u)" \\
google-chrome \\
  --ozone-platform=wayland \\
  --remote-debugging-port=9223 \\
  --remote-debugging-address=127.0.0.1 \\
  --user-data-dir="$HOME/podman-project/shopee_profile_debug" \\
  > /tmp/chrome-gui.log 2>&1 &
""".strip()

    cmd = [
        "ssh",
        "-F",
        ssh_config,
        "-o",
        "BatchMode=yes",
        ssh_alias,
        remote_script,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout.strip())
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Gagal menjalankan perintah SSH.")


if __name__ == "__main__":
    launch_chrome_for_login()
