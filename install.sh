#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APP_DIR="${HOME}/.local/share/applications"
USER_SYSTEMD_DIR="${HOME}/.config/systemd/user"
USER_CONF_DIR="${HOME}/.config/systemd/user.conf.d"
AUTOSTART_DIR="${HOME}/.config/autostart"

echo "[RAM++] Installing from ${REPO_DIR}..."

if ! python3 -c "import gi; gi.require_version('Gtk', '3.0'); import cairo" 2>/dev/null; then
  echo "[!] Missing GTK3/Cairo Python bindings. Install for your distro:"
  echo "    Debian/Ubuntu/Mint/Kali/Lubuntu: sudo apt install -y python3-gi gir1.2-gtk-3.0 python3-cairo x11-utils"
  echo "    Fedora / RHEL:                   sudo dnf install -y python3-gobject gtk3 python3-cairo xprop"
  echo "    Arch / Manjaro / EndeavourOS:    sudo pacman -S --needed python-gobject gtk3 python-cairo xorg-xprop"
  exit 1
fi

mkdir -p "${BIN_DIR}" "${APP_DIR}" "${USER_CONF_DIR}" "${AUTOSTART_DIR}"
ln -sf "${REPO_DIR}/ramplus/cli.py" "${BIN_DIR}/ram-management-plus"
chmod +x "${REPO_DIR}/ramplus/cli.py"

cat >"${AUTOSTART_DIR}/ram-management-plus-tray.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=RAM MANAGEMENT++ Status Dot
Exec=${BIN_DIR}/ram-management-plus tray
Hidden=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOF

cat >"${APP_DIR}/ram-management-plus.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=RAM MANAGEMENT++
GenericName=Automatic Linux RAM Optimizer & Crash Shield
Comment=LZ4 memory compression, focus-aware QoS, predictive pre-warming, and Auto Crash Shield
Exec=${BIN_DIR}/ram-management-plus ui
Icon=utilities-system-monitor
Terminal=false
Categories=System;Monitor;
Keywords=ram;memory;zram;gamemode;gameboost;optimizer;performance;
StartupNotify=true
EOF

cat >"${USER_CONF_DIR}/90-ramplus.conf" <<'EOF'
[Manager]
DefaultMemoryAccounting=yes
DefaultCPUAccounting=yes
EOF

if command -v systemctl >/dev/null 2>&1 && systemctl --user list-units >/dev/null 2>&1; then
  mkdir -p "${USER_SYSTEMD_DIR}"
  cat >"${USER_SYSTEMD_DIR}/ram-management-plus.service" <<EOF
[Unit]
Description=RAM MANAGEMENT++ Automatic Background Optimizer
After=default.target

[Service]
Type=simple
ExecStart=${BIN_DIR}/ram-management-plus daemon
Restart=always
RestartSec=3
CPUQuota=5%
MemoryHigh=48M
MemoryMax=64M
Environment=DISPLAY=${DISPLAY:-:0}
Environment=XAUTHORITY=%h/.Xauthority

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable --now ram-management-plus.service
  echo "[RAM++] Systemd user daemon active."
else
  mkdir -p "${AUTOSTART_DIR}"
  cat >"${AUTOSTART_DIR}/ram-management-plus-daemon.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=RAM MANAGEMENT++ Daemon
Exec=${BIN_DIR}/ram-management-plus daemon
Hidden=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOF
  echo "[RAM++] Added XDG autostart fallback (non-systemd session)."
fi

if [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
  setsid -f "${BIN_DIR}/ram-management-plus" tray </dev/null >/dev/null 2>&1 || true
fi

echo "[RAM++] Installed! Launch 'RAM MANAGEMENT++' from your app menu or run: ram-management-plus"
echo "        Optional one-time root tuning (LZ4 zram + swappiness + limits): sudo ${BIN_DIR}/ram-management-plus install-kernel"
