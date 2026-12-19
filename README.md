# RAM MANAGEMENT++

> **Automatic Linux RAM optimizer, LZ4 memory compressor, focus-aware CPU/I/O QoS scheduler, Auto Crash Prevention Shield, and GameBoost — built for low-RAM Linux desktops.**

**RAM MANAGEMENT++** helps Linux laptops and desktops run heavy multitasking workloads (browsers, IDEs, design tools, and games) smoothly without disk-swap freezes or unexpected app crashes. It pairs kernel-level `zram` compression and `cgroup2` working-set protection with an event-driven X11 focus listener and a pre-OOM crash shield.

---

## Features

- **Ultra-Low-Overhead Daemon & Single-Writer `tmpfs` Bus:** Adaptive polling (`8s` calm / `4s` moderate / `2s` critical or gaming), 6s GameBoost focus debounce (zero Alt-Tab flap storms), ALSA-first silent audio guard (skips `pactl`), mtime/inode-cached asset discovery, `(pid, starttime)` `/proc` cache, `wid`-cached X11 lookups, periodic cache pruning + `malloc_trim(0)`, and RAM-only `/run/user/$UID` state/snapshot bus shared by `tray` & idle-paused `ui`. Systemd unit capped at `CPUQuota=5%`, `MemoryHigh=48M`, `MemoryMax=64M`.
- **Zero-Fork Linux `ioprio_set`, cgroup2 `io.weight`, MGLRU & Intel HWP Boost:** Sets I/O QoS via direct `ioprio_set` syscall + transition-cached cgroup2 `cpu.weight`/`memory.low`/`io.weight`, enables Multi-Gen LRU working-set protection (`min_ttl_ms=1000`), `intel_pstate/hwp_dynamic_boost=1`, `vm.swappiness=10`, `vm.vfs_cache_pressure=50`, `vm.dirty_bytes=256 MiB`, and persistent `bfq` + `1 MiB` rotational HDD readahead. Never restarts already-mounted `/dev/zram` live to prevent kernel lockups.
- **Live Status Dot Panel Applet (`tray`) & About / Updater UI:** Minimal colored indicator dot in your panel (`Green` normal → `Yellow` moderate → `Red` critical → **Blinking Red** on RAM overflow, **Purple** while a game is launched, **Blinking Yellow** when Auto Crash Shield stops a hang/crash). Toggleable in the UI (completely hides from the panel when turned off) with an inline hover/click `i` legend badge and an **About** modal for GitHub links, version info, and explicit **Check for Updates** status.
- **Auto Crash Prevention Shield (Zero Tab Killing):**
  - **Non-Destructive Hang Recovery:** Detects and resumes unintentionally stalled (`T`-state) processes via `SIGCONT` without ever sending `SIGTERM` to browser renderers (eliminating `Aw, Snap!` / `RESULT_CODE_HUNG` tab wipes while multitasking).
  - **IO-Safe Zram Headroom & Compositor Guard:** Gently reclaims background cold memory into `zram` strictly below `72%` zram fullness and skips reclaim whenever disk `io` PSI stalls (`>= 12%`) or a heavy app is closing; locks `128 MiB` `memory.low` + `cpu.weight=450` + high I/O priority on the desktop compositor (`cinnamon`, `gnome-shell`, `kwin`, `Xorg`) so closing multi-GB apps stays stutter-free.
  - **System Limit Hardening (`install-kernel`):** Raises `vm.max_map_count=1048576`, `fs.inotify.max_user_watches=524288`, `nofile=65536`, and `Delegate=cpu cpuset io memory pids` + `LimitNICE=-10`, and safely drains leaked disk swap pages back into RAM/zram when headroom allows.
- **macOS-Style Focus-Aware QoS & Instant Close Teardown:**
  - Event-driven `xprop -spy` listener reacts to window focus changes in ~1–2 ms without external `SIGSTOP` freezes that break Chromium/Electron IPC.
  - Sets `cgroup2` `memory.low` (`256 MiB` focused app / `384 MiB` focused game) and `cpu.weight` (`400` foreground vs `50` background) plus transition-cached Best-Effort `ionice` (`-c 2 -n 1` foreground vs `-c 2 -n 6` background). Automatically grants exiting/shrinking heavy apps an 8s teardown boost + pauses reclaim so large apps close quickly without freezing the desktop.
- **Launch Turbo & Full AppImage/Flatpak Pre-Warming:** Scans new process spawns every 200 ms to immediately boost launch I/O and stream sequential `POSIX_FADV_WILLNEED` readahead across real host binaries, Flatpak Chromium blobs (`.pak`, `.bin`, `.so`), and all `~/Applications/*.AppImage` apps in the background.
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
git clone https://github.com/realsamay/Ram-Management-Plus.git
cd Ram-Management-Plus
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
