# RAM MANAGEMENT++

> **Automatic Linux RAM optimizer, LZ4 memory compressor, focus-aware CPU/I/O QoS scheduler, Auto Crash Prevention Shield, and GameBoost — built for low-RAM Linux desktops.**

**RAM MANAGEMENT++** helps Linux laptops and desktops run heavy multitasking workloads (browsers, IDEs, design tools, and games) smoothly without disk-swap freezes or unexpected app crashes. It pairs kernel-level `zram` compression and `cgroup2` working-set protection with an event-driven X11 focus listener and a pre-OOM crash shield.

---

## Features

- **In-RAM `lz4` Memory Compression (`zram`) & Smart VM Tuning:** Compresses cold background pages in RAM before touching slow disk swap (`vm.swappiness=15` alongside disk swap or `120` zram-only; `vm.page-cluster=0`, `vm.watermark_scale_factor=125`, `vm.dirty_bytes=64 MiB`). Never restarts already-mounted `/dev/zram` live to prevent kernel lockups.
- **Auto Crash Prevention Shield (Zero Tab Killing):**
  - **Non-Destructive Hang Recovery:** Detects and resumes unintentionally stalled (`T`-state) processes via `SIGCONT` without ever sending `SIGTERM` to browser renderers (eliminating `Aw, Snap!` / `RESULT_CODE_HUNG` tab wipes while multitasking).
  - **Zram-Safe Headroom Guard:** Gently reclaims background cold memory into `zram` strictly below `74%` zram fullness so background browser tabs never spill onto slow HDD/SDD swapfiles.
  - **System Limit Hardening (`install-kernel`):** Raises `vm.max_map_count=1048576`, `fs.inotify.max_user_watches=524288`, `nofile=65536`, and `Delegate=cpu cpuset io memory pids` + `LimitNICE=-10`.
- **macOS-Style Focus-Aware QoS (No App Freezes / No "Not Responding"):**
  - Event-driven `xprop -spy` listener reacts to window focus changes in ~1–2 ms without external `SIGSTOP` freezes that break Chromium/Electron IPC.
  - Sets `cgroup2` `memory.low` (`256 MiB` focused app / `384 MiB` focused game) and `cpu.weight` (`400` foreground vs `50` background) plus transition-cached Best-Effort `ionice` (`-c 2 -n 1` foreground vs `-c 2 -n 6` background, avoiding `Idle` starvation so browsers stay responsive).
- **Predictive App Pre-Warming:** Learns app switch transitions in `habits.json` and warms frequently/next-used binaries into the Linux Page Cache via non-blocking `POSIX_FADV_WILLNEED`.
- **Auto GameBoost With Instant Minimize Yield:** Automatically detects Roblox (`Sober`), Steam, Minecraft, Lutris/Heroic, and Vinegar when their window is focused; immediately yields game priority, restores desktop animations/power profile, and promotes the browser to foreground the moment you minimize or Alt-Tab away.

---

## Supported Distros

Tested and structured to run across Linux distributions (`Python 3.10+`, `GTK3`, `Cairo`):
- **Debian / Ubuntu / Linux Mint / Lubuntu / Kali Linux:** Configures `/etc/default/zramswap` if `zram-tools` is present, or installs a persistent `ramplus-zram.service` systemd unit when neither `zramswap` nor `zram-generator` exists.
- **Fedora / RHEL / openSUSE:** Configures `/etc/systemd/zram-generator.conf`.
- **Arch / Manjaro / EndeavourOS / non-systemd desktops:** Uses `systemd-zram-generator` or raw `modprobe zram`, with XDG autostart fallback when `systemd --user` is unavailable.

---

## Quick Install

```bash
git clone https://github.com/realsamay/RAM-MANAGEMENT-.git
cd RAM-MANAGEMENT-
chmod +x install.sh
./install.sh
sudo ~/.local/bin/ram-management-plus install-kernel   # Optional one-time root sysctl/zram/limits boost (reboot to apply zram size/limits)
```

---

## CLI Usage

```bash
ram-management-plus            # Launch the GTK3 Control Center UI
ram-management-plus status     # Print live RAM, % saved, zram, Crash Shield & app states
ram-management-plus benchmark  # Measure live compression, 4K swap latency & pre-warm speed
ram-management-plus profile <auto|balanced|fps>
sudo ram-management-plus install-kernel
```
