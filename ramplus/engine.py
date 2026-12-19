"""Core macOS-inspired RAM Management++, App Nap, Memory Pressure, and GameBoost engine."""

from __future__ import annotations

import atexit
import ctypes
import gc
import json
import os
import platform
import re
import shutil
import signal
import sqlite3
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from ramplus.kernel import (
    detect_kernel_tuning_status,
    read_meminfo,
    read_psi,
    read_swap_stats,
)

HOME = Path.home()
CONFIG_DIR = HOME / ".config" / "ram-management-plus"
CONFIG_FILE = CONFIG_DIR / "config.json"
LEGACY_GB_CONFIG = HOME / ".config" / "gameboost" / "config.json"
STATE_DIR = HOME / ".local" / "state" / "ram-management-plus"
HABITS_FILE = STATE_DIR / "habits.json"
_XDG_RUN = Path(os.environ.get("XDG_RUNTIME_DIR", "")) if os.environ.get("XDG_RUNTIME_DIR") else None
RUNTIME_DIR = (_XDG_RUN / "ram-management-plus") if (_XDG_RUN is not None and _XDG_RUN.is_dir()) else STATE_DIR
STATE_FILE = RUNTIME_DIR / "state.json"
STATUS_FILE = RUNTIME_DIR / "status.json"

WORKER_PROC_FLAGS = (
    "--type=renderer",
    "Web Content",
    "Isolated Web Co",
)

APP_BINARY_PATHS: Dict[str, Tuple[Path, ...]] = {
    "Spotify": (
        Path("/usr/share/spotify/spotify"),
        Path("/var/lib/flatpak/app/com.spotify.Client/current/active/files/extra/share/spotify/spotify"),
    ),
    "Brave": (
        Path("/opt/brave.com/brave/brave"),
        Path("/var/lib/flatpak/app/com.brave.Browser/current/active/files/brave/brave"),
        Path("/var/lib/flatpak/app/com.brave.Browser/current/active/files/brave/resources.pak"),
        Path("/var/lib/flatpak/app/com.brave.Browser/current/active/files/brave/v8_context_snapshot.bin"),
        Path("/var/lib/flatpak/app/com.brave.Browser/current/active/files/brave/icudtl.dat"),
        Path("/var/lib/flatpak/app/com.brave.Browser/current/active/files/brave/libffmpeg.so"),
    ),
    "Firefox": (Path("/usr/bin/firefox"),),
    "VS Code": (Path("/usr/share/code/code"),),
    "Chromium": (Path("/usr/bin/chromium"),),
    "Helium": (Path("/usr/bin/helium"),),
}

COMPOSITOR_COMMS = frozenset({
    "cinnamon", "gnome-shell", "kwin_x11", "kwin_wayland", "xfwm4", "mutter", "marco", "openbox", "Xorg", "Xwayland", "plank",
})

SOBER_CONFIG_FILE = HOME / ".var" / "app" / "org.vinegarhq.Sober" / "config" / "sober" / "config.json"
SOBER_XML_FILE = HOME / ".var" / "app" / "org.vinegarhq.Sober" / "data" / "sober" / "appData" / "GlobalBasicSettings_13.xml"
SOBER_FRM_FILE = HOME / ".var" / "app" / "org.vinegarhq.Sober" / "data" / "sober" / "appData" / "frm.cfg"
SOBER_STORAGE_DB = HOME / ".var" / "app" / "org.vinegarhq.Sober" / "data" / "sober" / "appData" / "rbx-storage.db"

DEFAULT_CONFIG: Dict[str, Any] = {
    "engine_enabled": True,
    "crash_prevent_enabled": True,
    "app_nap_enabled": True,
    "app_nap_idle_seconds": 45,
    "app_nap_active_cpu_pct": 8.0,
    "audio_safe_guard": True,
    "auto_gameboost_enabled": True,
    "prewarm_apps_enabled": True,
    "profile": "auto",  # auto | balanced | fps
    "disable_desktop_animations_in_game": True,
    "boost_nice": -10,
    "notifications": True,
    "tray_enabled": True,
    "poll_interval_seconds": 2.0,
    "protected_labels": [],
    "game_matchers": [
        {"name": "Sober (Roblox)", "cmdline_any": ["org.vinegarhq.Sober", "/app/bin/sober"], "comm_any": ["sober"]},
        {"name": "Vinegar", "cmdline_any": ["org.vinegarhq.Vinegar"], "comm_any": ["vinegar"]},
        {"name": "Steam Game", "cmdline_any": ["/steamapps/common/", "SteamLaunch AppId="], "comm_any": ["reaper"]},
        {"name": "Minecraft", "cmdline_any": ["prismlauncher", "net.minecraft", "com.mojang"], "comm_any": ["prismlauncher"]},
        {"name": "Lutris / Heroic Game", "cmdline_any": ["lutris-wrapper", "heroicgameslauncher"], "comm_any": []},
    ],
    "managed_apps": [
        {"label": "Brave", "comm_prefixes": ["brave"], "cmdline_any": ["/opt/brave.com", "com.brave.Browser"]},
        {"label": "Helium", "comm_prefixes": ["helium", "chrome"], "cmdline_any": ["helium"]},
        {"label": "Firefox", "comm_prefixes": ["firefox", "Web Content", "Isolated Web Co"], "cmdline_any": ["firefox"]},
        {"label": "Chromium", "comm_prefixes": ["chromium"], "cmdline_any": ["chromium"]},
        {"label": "Spotify", "comm_prefixes": ["spotify"], "cmdline_any": ["/usr/share/spotify"]},
        {"label": "WordCraft", "comm_prefixes": ["wordcraft"], "cmdline_any": ["wordcraft-"]},
        {"label": "PdfCraft", "comm_prefixes": ["pdfcraft"], "cmdline_any": ["pdfcraft", "ai.storyteller.pdfcraft"]},
        {"label": "FilmCraft", "comm_prefixes": ["filmcraft"], "cmdline_any": ["filmcraft", "ai.storyteller.filmcraft"]},
        {"label": "EffectCraft", "comm_prefixes": ["effectcraft"], "cmdline_any": ["effectcraft-"]},
        {"label": "FigCraft", "comm_prefixes": ["figcraft"], "cmdline_any": ["figcraft-"]},
        {"label": "VectorCraft", "comm_prefixes": ["vectorcraft"], "cmdline_any": ["vectorcraft-"]},
        {"label": "GridCraft", "comm_prefixes": ["gridcraft"], "cmdline_any": ["gridcraft"]},
        {"label": "Kdenlive", "comm_prefixes": ["kdenlive"], "cmdline_any": ["org.kde.kdenlive"]},
        {"label": "Shotcut", "comm_prefixes": ["shotcut"], "cmdline_any": ["org.shotcut.Shotcut"]},
        {"label": "Telegram", "comm_prefixes": ["Telegram", "telegram"], "cmdline_any": ["org.telegram.desktop"]},
        {"label": "Emojify", "comm_prefixes": ["emojify"], "cmdline_any": ["xyz.riothedev.emojify"]},
        {"label": "Blink Settings", "comm_prefixes": [], "cmdline_any": ["blink/main.py settings"]},
        {"label": "VS Code", "comm_prefixes": ["code"], "cmdline_any": ["/usr/share/code", "com.visualstudio.code"]},
        {"label": "LibreOffice", "comm_prefixes": ["soffice.bin"], "cmdline_any": ["soffice.bin"]},
    ],
    "never_freeze_substrings": [
        "Xorg",
        "Xwayland",
        "cinnamon",
        "gnome-shell",
        "kwin",
        "xfwm4",
        "plank",
        "blink/main.py daemon",
        "pipewire",
        "wireplumber",
        "pulseaudio",
        "sonobus",
        "easyeffects",
        "vesktop",
        "discord",
        "gsr-ui",
        "gsr-global-hotkeys",
        "gsr-game-tracker",
        "kms-server-proxy",
        "ram-management-plus",
        "ramplus",
        "gameboost",
    ],
    "pause_user_services": [],
}

SHELL_WRAPPER_COMMS = frozenset({
    "bash", "sh", "zsh", "dash", "fish", "grep", "egrep", "fgrep", "rg",
    "cat", "ls", "head", "tail", "awk", "sed", "find", "ps", "pgrep",
    "pkill", "journalctl", "env", "timeout",
})


_CFG_CACHE: Dict[str, Any] = {}
_STATE_CACHE: Dict[str, Any] = {}
_DEFAULT_CFG_JSON = json.dumps(DEFAULT_CONFIG)


def load_config() -> Dict[str, Any]:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_FILE.exists():
        cfg = json.loads(_DEFAULT_CFG_JSON)
        if LEGACY_GB_CONFIG.exists():
            try:
                old = json.loads(LEGACY_GB_CONFIG.read_text(encoding="utf-8"))
                for key in ("profile", "notifications", "boost_nice", "pause_user_services"):
                    if key in old:
                        cfg[key] = old[key]
            except Exception:
                pass
        save_config(cfg)
        return cfg
    try:
        st = CONFIG_FILE.stat()
        key = (str(CONFIG_FILE), st.st_mtime_ns, st.st_size, st.st_ino)
        raw_merged = _CFG_CACHE.get("json") if _CFG_CACHE.get("key") == key else None
        if raw_merged is None:
            user_cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            merged = json.loads(_DEFAULT_CFG_JSON)
            merged.update(user_cfg)
            raw_merged = json.dumps(merged)
            _CFG_CACHE["key"] = key
            _CFG_CACHE["json"] = raw_merged
            return merged
        return json.loads(raw_merged)
    except Exception:
        return json.loads(_DEFAULT_CFG_JSON)


def save_config(cfg: Dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, CONFIG_FILE)
    _CFG_CACHE.clear()


def load_state() -> Dict[str, Any]:
    if not STATE_FILE.exists():
        return {}
    try:
        st = STATE_FILE.stat()
        key = (str(STATE_FILE), st.st_mtime_ns, st.st_size, st.st_ino)
        raw_json = _STATE_CACHE.get("json") if _STATE_CACHE.get("key") == key else None
        if raw_json is None:
            raw_json = STATE_FILE.read_text(encoding="utf-8")
            data = json.loads(raw_json)
            if not isinstance(data, dict):
                return {}
            _STATE_CACHE["key"] = key
            _STATE_CACHE["json"] = raw_json
            return data
        data = json.loads(raw_json)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_state(state: Dict[str, Any]) -> None:
    encoded = json.dumps(state, indent=2) + "\n"
    if _STATE_CACHE.get("json") == encoded and STATE_FILE.exists():
        return
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(encoded, encoding="utf-8")
    os.replace(tmp, STATE_FILE)
    try:
        st = STATE_FILE.stat()
        _STATE_CACHE["key"] = (str(STATE_FILE), st.st_mtime_ns, st.st_size, st.st_ino)
        _STATE_CACHE["json"] = encoded
    except OSError:
        _STATE_CACHE.clear()


def clear_state() -> None:
    _STATE_CACHE.clear()
    try:
        STATE_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def publish_status_snapshot(
    pressure: Dict[str, Any],
    state: Dict[str, Any],
    games: List[str],
) -> None:
    """Writes one compact RAM-only snapshot on tmpfs so tray/UI skip duplicate /proc scans."""
    try:
        STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "ts": round(time.time(), 2),
            "pressure": pressure,
            "games": games,
            "gameboost_active": bool(state.get("gameboost_active")),
            "crash_shields": list(state.get("crash_shields") or [])[-3:],
            "prewarmed_apps": list(state.get("prewarmed_apps") or [])[:4],
            "baseline": state.get("baseline") or {},
        }
        tmp = STATUS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, STATUS_FILE)
    except OSError:
        pass


def read_status_snapshot(max_age: float = 15.0) -> Optional[Dict[str, Any]]:
    """Reads daemon's tmpfs snapshot if fresh; returns None if daemon is stopped or stale."""
    try:
        data = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict) and (time.time() - float(data.get("ts", 0.0))) <= max_age:
            return data
    except Exception:
        pass
    return None


_PROC_META_CACHE: Dict[Tuple[int, int], Tuple[str, str]] = {}


def get_proc_info(pid: int) -> Optional[Dict[str, Any]]:
    base = Path(f"/proc/{pid}")
    try:
        if base.stat().st_uid != os.getuid():
            return None
        stat_text = (base / "stat").read_text(encoding="utf-8", errors="ignore")
        rparen = stat_text.rfind(")")
        if rparen == -1:
            return None
        after = stat_text[rparen + 2 :].split()
        ppid = int(after[1])
        cpu_ticks = int(after[11]) + int(after[12])
        starttime = int(after[19])
        state_char = after[0]
        meta_key = (pid, starttime)
        meta = _PROC_META_CACHE.get(meta_key)
        if meta is None:
            comm = (base / "comm").read_text(encoding="utf-8", errors="ignore").strip()
            cmd_raw = (base / "cmdline").read_bytes()
            cmdline = cmd_raw.replace(b"\x00", b" ").decode("utf-8", errors="ignore").strip()
            meta = (comm, cmdline)
            _PROC_META_CACHE[meta_key] = meta
        else:
            comm, cmdline = meta
        rss_kb = 0
        swap_kb = 0
        for line in (base / "status").read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("VmRSS:"):
                rss_kb = int(line.split()[1])
            elif line.startswith("VmSwap:"):
                swap_kb = int(line.split()[1])
        return {
            "pid": pid,
            "ppid": ppid,
            "comm": comm,
            "cmdline": cmdline,
            "cpu_ticks": cpu_ticks,
            "starttime": starttime,
            "state": state_char,
            "rss_kb": rss_kb,
            "swap_kb": swap_kb,
        }
    except (OSError, ValueError, IndexError):
        return None


def scan_user_procs() -> List[Dict[str, Any]]:
    uid = os.getuid()
    procs: List[Dict[str, Any]] = []
    live_keys: Set[Tuple[int, int]] = set()
    try:
        for entry in os.scandir("/proc"):
            if not entry.name.isdigit():
                continue
            try:
                if entry.stat().st_uid != uid:
                    continue
            except OSError:
                continue
            info = get_proc_info(int(entry.name))
            if info is not None:
                procs.append(info)
                live_keys.add((info["pid"], info["starttime"]))
    except OSError:
        pass
    if len(_PROC_META_CACHE) > len(live_keys) + 32:
        for k in list(_PROC_META_CACHE):
            if k not in live_keys:
                _PROC_META_CACHE.pop(k, None)
    return procs


def get_active_window_id() -> Optional[str]:
    if not shutil.which("xprop"):
        return None
    try:
        out = subprocess.check_output(
            ["xprop", "-root", "_NET_ACTIVE_WINDOW"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=0.25,
        )
        if "window id #" not in out:
            return None
        wid = out.split("window id #")[-1].strip().split()[0]
        return wid if wid and wid != "0x0" else None
    except Exception:
        return None


_WIN_INFO_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}


def get_focused_window_info(wid: Optional[str] = None) -> Dict[str, Any]:
    """Reads focused X11 window metadata with a short per-window cache to avoid 250ms xprop stalls."""
    info: Dict[str, Any] = {"wid": wid, "pid": None, "wm_class": "", "wm_name": "", "gtk_app_id": ""}
    wid = wid or get_active_window_id()
    info["wid"] = wid
    if not wid or not shutil.which("xprop"):
        return info
    now = time.monotonic()
    cached = _WIN_INFO_CACHE.get(wid)
    if cached is not None and (now - cached[0]) < 30.0 and "not responding" not in (cached[1].get("wm_name") or ""):
        return dict(cached[1])
    try:
        out = subprocess.check_output(
            ["xprop", "-id", wid, "_NET_WM_PID", "WM_CLASS", "WM_NAME", "_GTK_APPLICATION_ID"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=0.2,
        )
        for line in out.splitlines():
            if line.startswith("_NET_WM_PID") and "=" in line:
                val = line.split("=", 1)[1].strip()
                if val.isdigit():
                    info["pid"] = int(val)
            elif line.startswith("WM_CLASS") and "=" in line:
                info["wm_class"] = line.split("=", 1)[1].replace('"', "").replace(",", " ").strip().lower()
            elif line.startswith("WM_NAME") and "=" in line:
                info["wm_name"] = line.split("=", 1)[1].strip().strip('"').lower()
            elif line.startswith("_GTK_APPLICATION_ID") and "=" in line:
                info["gtk_app_id"] = line.split("=", 1)[1].strip().strip('"').lower()
        if len(_WIN_INFO_CACHE) >= 64:
            _WIN_INFO_CACHE.clear()
        _WIN_INFO_CACHE[wid] = (now, dict(info))
    except Exception:
        pass
    return info


def get_focused_pid() -> Optional[int]:
    return get_focused_window_info().get("pid")


def match_window_label(
    win: Dict[str, Any],
    cfg: Dict[str, Any],
    procs_by_pid: Optional[Dict[int, Dict[str, Any]]] = None,
) -> Optional[str]:
    """Resolves focused X11 window to a managed app label, including Flatpak/container windows where _NET_WM_PID is namespaced."""
    pid = win.get("pid")
    if pid:
        fproc = procs_by_pid.get(pid) if procs_by_pid is not None else get_proc_info(pid)
        if fproc:
            lbl = match_app_label(fproc, cfg)
            if lbl:
                return lbl

    class_id = f"{win.get('wm_class', '')} {win.get('gtk_app_id', '')}".lower()
    wm_name = (win.get("wm_name") or "").lower()
    hay = f"{class_id} {wm_name}".strip() if "not responding" in wm_name else class_id
    if not hay:
        return None
    tokens = set(hay.split())
    for rule in cfg.get("managed_apps", []):
        lbl_low = rule["label"].lower()
        first_word = lbl_low.split()[0]
        if any(len(p) >= 3 and any(tok.startswith(p.lower()) for tok in tokens) for p in rule.get("comm_prefixes", [])):
            return rule["label"]
        if any(tok.lower() in hay for tok in rule.get("cmdline_any", [])):
            return rule["label"]
        if (len(lbl_low) >= 4 and lbl_low in hay) or (len(first_word) >= 4 and first_word in tokens):
            return rule["label"]
    return None


def _has_running_alsa_pcm() -> Optional[bool]:
    """Ultra-fast (<0.1ms) check via /proc/asound whether any audio stream is RUNNING."""
    asound = Path("/proc/asound")
    if not asound.is_dir():
        return None
    saw_any = False
    for st in asound.glob("card*/pcm*/sub*/status"):
        saw_any = True
        try:
            if "state: RUNNING" in st.read_text(encoding="utf-8", errors="ignore"):
                return True
        except OSError:
            continue
    return False if saw_any else None


def get_audio_active_pids() -> Set[int]:
    """Returns PIDs actively outputting or capturing audio, skipping 1s pactl calls when silent."""
    pids: Set[int] = set()
    if _has_running_alsa_pcm() is False:
        return pids
    if not shutil.which("pactl"):
        return pids
    for subcmd in ("sink-inputs", "source-outputs"):
        try:
            out = subprocess.check_output(
                ["pactl", "list", subcmd],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=0.2,
            )
            corked = False
            cur_pid: Optional[int] = None
            for line in out.splitlines():
                s = line.strip()
                if s.startswith("Sink Input #") or s.startswith("Source Output #"):
                    if cur_pid and not corked:
                        pids.add(cur_pid)
                    corked = False
                    cur_pid = None
                elif s.startswith("Corked:"):
                    corked = "yes" in s.lower()
                elif s.startswith("application.process.id ="):
                    val = s.split("=", 1)[1].strip().strip('"')
                    if val.isdigit():
                        cur_pid = int(val)
            if cur_pid and not corked:
                pids.add(cur_pid)
        except Exception:
            continue
    return pids


def is_on_ac_power() -> bool:
    for supply in sorted(Path("/sys/class/power_supply").glob("*")):
        online = supply / "online"
        if online.exists():
            try:
                if online.read_text().strip() == "1":
                    return True
            except OSError:
                continue
    return True


def resolve_effective_profile(cfg: Dict[str, Any]) -> str:
    prof = str(cfg.get("profile", "auto")).lower()
    if prof in ("balanced", "fps"):
        return prof
    return "balanced" if is_on_ac_power() else "fps"


def match_app_label(proc: Dict[str, Any], cfg: Dict[str, Any]) -> Optional[str]:
    haystack = f"{proc['comm']} {proc['cmdline']}"
    if any(tok in haystack for tok in cfg.get("never_freeze_substrings", [])):
        return None
    for rule in cfg.get("managed_apps", []):
        if any(proc["comm"].startswith(pref) for pref in rule.get("comm_prefixes", [])) or any(
            tok in proc["cmdline"] for tok in rule.get("cmdline_any", [])
        ):
            return rule["label"]
    return None


def detect_running_games(procs: List[Dict[str, Any]], cfg: Dict[str, Any]) -> Tuple[List[str], List[int]]:
    names: Set[str] = set()
    game_pids: List[int] = []
    my_pid = os.getpid()
    for p in procs:
        if p["pid"] == my_pid or p["comm"] in SHELL_WRAPPER_COMMS:
            continue
        cmd = p["cmdline"]
        if "ram-management-plus" in cmd or "ramplus" in cmd or "gameboost" in cmd:
            continue
        for matcher in cfg.get("game_matchers", []):
            if p["comm"] in matcher.get("comm_any", []) or any(tok in cmd for tok in matcher.get("cmdline_any", [])):
                names.add(matcher["name"])
                game_pids.append(p["pid"])
                break
    return sorted(names), game_pids


def is_game_window_focused(win: Dict[str, Any], game_pids: Set[int], cfg: Dict[str, Any]) -> bool:
    """True only when a detected game window (by PID or WM_CLASS/app_id, never page title) is currently focused."""
    if not game_pids:
        return False
    if win.get("pid") in game_pids:
        return True
    class_id = f"{win.get('wm_class', '')} {win.get('gtk_app_id', '')}".lower()
    if not class_id.strip():
        return False
    for matcher in cfg.get("game_matchers", []):
        tokens = [t.lower() for t in (matcher.get("comm_any", []) + matcher.get("cmdline_any", [])) if len(t) >= 3]
        if any(tok in class_id for tok in tokens):
            return True
    return False


def is_user_service_active(unit: str) -> bool:
    try:
        return subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit], timeout=1.5).returncode == 0
    except Exception:
        return False


def send_notice(cfg: Dict[str, Any], title: str, body: str) -> None:
    if not cfg.get("notifications", True) or not shutil.which("notify-send"):
        return
    try:
        subprocess.Popen(
            ["notify-send", "-a", "RAM MANAGEMENT++", "-t", "3000", title, body],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


_WARMED_CACHE_TS: Dict[Path, float] = {}


def _match_host_label_for_appimage(path: Path, cfg: Optional[Dict[str, Any]] = None) -> str:
    stem_low = path.stem.lower()
    if cfg:
        for rule in cfg.get("managed_apps", []):
            lbl = rule.get("label", "")
            first = lbl.lower().split()[0] if lbl else ""
            if (len(first) >= 4 and first in stem_low) or any(t.lower() in stem_low for t in rule.get("comm_prefixes", [])):
                return lbl
    raw = re.split(r"[-_][0-9]|[-_]linux", path.stem, maxsplit=1)[0]
    return raw.strip("-_") or path.stem


_ASSET_PATHS_CACHE: Dict[str, Any] = {}


def _dir_mtime_ns(p: Path) -> int:
    try:
        return p.stat().st_mtime_ns
    except OSError:
        return 0


def discover_app_asset_paths(
    extra_paths: Optional[Dict[str, str]] = None,
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, List[Path]]:
    """Collects host binaries, Chromium blobs & AppImages with mtime/TTL caching (avoids 1s HDD walks)."""
    apps_dir = HOME / "Applications"
    fp_sys = Path("/var/lib/flatpak/app")
    fp_usr = HOME / ".local/share/flatpak/app"
    extra_key = tuple(sorted((k, v) for k, v in (extra_paths or {}).items()))
    cache_key = (str(HOME), _dir_mtime_ns(apps_dir), _dir_mtime_ns(fp_sys), _dir_mtime_ns(fp_usr), extra_key)
    now = time.monotonic()
    if _ASSET_PATHS_CACHE.get("key") == cache_key and (now - _ASSET_PATHS_CACHE.get("ts", 0.0)) < 600.0:
        return {k: list(v) for k, v in _ASSET_PATHS_CACHE["data"].items()}

    all_map: Dict[str, List[Path]] = {lbl: list(paths) for lbl, paths in APP_BINARY_PATHS.items()}
    for lbl, exe_str in (extra_paths or {}).items():
        if not exe_str or exe_str.startswith("/tmp/.mount_") or exe_str.startswith("/app/"):
            continue
        p = Path(exe_str)
        if p not in all_map.setdefault(lbl, []):
            all_map[lbl].append(p)

    if apps_dir.is_dir():
        for appimg in sorted(apps_dir.glob("*.AppImage")):
            lbl = _match_host_label_for_appimage(appimg, cfg)
            if appimg not in all_map.setdefault(lbl, []):
                all_map[lbl].append(appimg)

    for fp_root in (fp_sys, fp_usr):
        if not fp_root.is_dir():
            continue
        for app_dir in sorted(fp_root.iterdir()):
            files_dir = app_dir / "current" / "active" / "files"
            if not files_dir.is_dir():
                continue
            app_id_low = app_dir.name.lower()
            lbl = app_dir.name.rsplit(".", 1)[-1]
            if cfg:
                for rule in cfg.get("managed_apps", []):
                    if any(tok.lower() in app_id_low for tok in rule.get("cmdline_any", [])) or rule["label"].lower().replace(" ", "") in app_id_low.replace(".", ""):
                        lbl = rule["label"]
                        break
            bin_dir = files_dir / "bin"
            if bin_dir.is_dir():
                for cand in sorted(bin_dir.iterdir()):
                    if cand.is_file() and cand not in all_map.setdefault(lbl, []):
                        all_map[lbl].append(cand)
                        break
    _ASSET_PATHS_CACHE["key"] = cache_key
    _ASSET_PATHS_CACHE["ts"] = now
    _ASSET_PATHS_CACHE["data"] = {k: list(v) for k, v in all_map.items()}
    return all_map


def prewarm_app_binaries(
    max_total_mb: int = 240,
    preferred_labels: Optional[List[str]] = None,
    warmed_out: Optional[List[str]] = None,
    extra_paths: Optional[Dict[str, str]] = None,
    cfg: Optional[Dict[str, Any]] = None,
    force: bool = False,
    should_abort: Optional[Any] = None,
) -> int:
    """Issues non-blocking sequential POSIX_FADV_WILLNEED readahead on heavy binaries, AppImages & assets."""
    if not hasattr(os, "posix_fadvise"):
        return 0

    all_map = discover_app_asset_paths(extra_paths=extra_paths, cfg=cfg)
    ordered_labels: List[str] = []
    seen_labels: Set[str] = set()
    for lbl in list(preferred_labels or []) + list(all_map.keys()):
        if lbl in all_map and lbl not in seen_labels:
            ordered_labels.append(lbl)
            seen_labels.add(lbl)

    now = time.monotonic()
    hinted_mb = 0
    per_file_cap_bytes = 96 * 1024 * 1024
    for lbl in ordered_labels:
        if hinted_mb >= max_total_mb or (should_abort and should_abort()):
            break
        for path in all_map[lbl]:
            if hinted_mb >= max_total_mb or (should_abort and should_abort()):
                break
            if not path.is_file():
                continue
            if not force and (now - _WARMED_CACHE_TS.get(path, 0.0)) < 120.0:
                if warmed_out is not None and lbl not in warmed_out:
                    warmed_out.append(lbl)
                continue
            try:
                sz = min(path.stat().st_size, per_file_cap_bytes, (max_total_mb - hinted_mb) * 1024 * 1024)
                if sz <= 0:
                    continue
                fd = os.open(path, os.O_RDONLY)
                try:
                    os.posix_fadvise(fd, 0, sz, os.POSIX_FADV_WILLNEED)
                    _WARMED_CACHE_TS[path] = now
                    hinted_mb += max(1, sz // (1024 * 1024))
                    if warmed_out is not None and lbl not in warmed_out:
                        warmed_out.append(lbl)
                finally:
                    os.close(fd)
            except OSError:
                continue
    return hinted_mb


class HabitTracker:
    """Zero-overhead online learner for app switch patterns and adaptive App Nap timeouts."""

    def __init__(self, path: Path = HABITS_FILE) -> None:
        self.path = path
        self.data: Dict[str, Any] = self._load()
        self._dirty = False
        self._last_save = 0.0
        self._last_focus: Optional[str] = None

    def _load(self) -> Dict[str, Any]:
        default = {"counts": {}, "transitions": {}, "idle_sec": {}, "quick_wakes": {}, "exe_paths": {}}
        if not self.path.exists():
            return default
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key in default:
                    if isinstance(raw.get(key), dict):
                        default[key] = raw[key]
                # Drop stale ephemeral FUSE paths saved by earlier versions
                default["exe_paths"] = {
                    k: v for k, v in default["exe_paths"].items()
                    if isinstance(v, str) and not v.startswith("/tmp/.mount_") and not v.startswith("/app/")
                }
        except Exception:
            pass
        return default

    def maybe_save(self, now: Optional[float] = None, force: bool = False) -> None:
        if not self._dirty:
            return
        ts = time.monotonic() if now is None else now
        if not force and (ts - self._last_save) < 5.0:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)
        self._dirty = False
        self._last_save = ts

    def record_focus(self, label: Optional[str]) -> None:
        if not label or label == self._last_focus:
            return
        counts = self.data["counts"]
        counts[label] = int(counts.get(label, 0)) + 1
        if self._last_focus:
            trans = self.data["transitions"].setdefault(self._last_focus, {})
            trans[label] = int(trans.get(label, 0)) + 1
        self._last_focus = label
        self._dirty = True

    def record_exe(self, label: str, pid: int) -> None:
        if not label:
            return
        cur = self.data["exe_paths"].get(label, "")
        if cur and not cur.startswith("/tmp/.mount_") and not cur.startswith("/app/"):
            return
        try:
            exe = Path(f"/proc/{pid}/exe").resolve()
            s = str(exe)
            if s.startswith("/tmp/.mount_") or s.startswith("/app/"):
                return
            if exe.is_file() and exe.stat().st_size >= 1024 * 1024:
                self.data["exe_paths"][label] = s
                self._dirty = True
        except OSError:
            pass

    def record_wake(self, label: str, napped_seconds: float, base_idle: float) -> float:
        idle_map = self.data["idle_sec"]
        cur = float(idle_map.get(label, base_idle))
        if napped_seconds < 30.0:
            cur = min(180.0, max(cur, base_idle) + 20.0)
            qw = self.data["quick_wakes"]
            qw[label] = int(qw.get(label, 0)) + 1
            idle_map[label] = round(cur, 1)
            self._dirty = True
        elif napped_seconds >= 180.0 and label in idle_map:
            cur = max(25.0, cur - 5.0)
            idle_map[label] = round(cur, 1)
            self._dirty = True
        return cur

    def effective_idle_seconds(self, label: str, base_idle: float, pressure_level: str) -> float:
        limit = float(self.data["idle_sec"].get(label, base_idle))
        if pressure_level == "CRITICAL":
            return min(limit, 10.0)
        if pressure_level == "ELEVATED":
            return min(limit, 25.0)
        return max(20.0, min(limit, 180.0))

    def ordered_prewarm_labels(self, current_label: Optional[str] = None) -> List[str]:
        counts = self.data["counts"]
        trans = self.data["transitions"].get(current_label, {}) if current_label else {}
        known = set(APP_BINARY_PATHS) | set(counts) | set(trans)
        return sorted(
            known,
            key=lambda lbl: (int(trans.get(lbl, 0)) * 3 + int(counts.get(lbl, 0))),
            reverse=True,
        )


def habits_summary(path: Path = HABITS_FILE) -> Dict[str, Any]:
    """Returns compact summary of learned focus frequency and adaptive timeouts."""
    ht = HabitTracker(path)
    counts = sorted(ht.data["counts"].items(), key=lambda kv: int(kv[1]), reverse=True)
    return {
        "top_apps": counts[:4],
        "adapted_timeouts": dict(ht.data["idle_sec"]),
        "quick_wakes": dict(ht.data["quick_wakes"]),
    }


def select_nap_pids(plist: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Background GUI apps and browser/Electron renderers must never be SIGSTOPed.

    Chromium/Firefox/Electron renderers share Mojo IPC & hung-page watchdogs with
    the browser UI, so external SIGSTOP triggers crashes and 'Not Responding' dialogs.
    Daemon optimization uses kernel cgroup2 CPU/memory QoS + zram-safe reclaim instead.
    """
    _ = plist
    return []


def _proc_cgroup_dir(pid: int) -> Optional[Path]:
    try:
        rel = Path(f"/proc/{pid}/cgroup").read_text(encoding="utf-8", errors="ignore").strip()
        if ":" in rel:
            cg = Path("/sys/fs/cgroup" + rel.split(":", 2)[2])
            if cg.is_dir():
                return cg
    except OSError:
        pass
    return None


def _cg_mem_pressure_some10(cg: Path) -> float:
    mp = cg / "memory.pressure"
    try:
        if mp.exists():
            for line in mp.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("some "):
                    for tok in line.split()[1:]:
                        k, v = tok.split("=", 1)
                        if k == "avg10":
                            return float(v)
    except Exception:
        pass
    return 0.0


def smart_memory_purge(pressure_level: str) -> None:
    """Safely drop dentries/inodes only when running as root (avoids silent PermissionError noise)."""
    if os.geteuid() != 0 or pressure_level not in ("ELEVATED", "CRITICAL"):
        return
    try:
        with open("/proc/sys/vm/drop_caches", "w", encoding="utf-8") as f:
            f.write("2")
    except OSError:
        pass


_RECLAIM_COOLDOWN_TS: Dict[Path, float] = {}
_CG_WRITE_CACHE: Dict[Tuple[Path, str], str] = {}


def _write_cg_cached(cg: Path, fname: str, val: str) -> None:
    key = (cg, fname)
    if _CG_WRITE_CACHE.get(key) == val:
        return
    f = cg / fname
    if f.exists():
        try:
            f.write_text(val, encoding="utf-8")
            _CG_WRITE_CACHE[key] = val
        except OSError:
            pass


def focus_ram_and_reclaim(
    focused_pids: Set[int],
    bg_pids: Set[int],
    pressure_level: str,
    guard_pids: Optional[Set[int]] = None,
    zram_used_pct: float = 0.0,
    game_active: bool = False,
    crash_prevent: bool = False,
    io_psi_some10: float = 0.0,
    pause_reclaim: bool = False,
    compositor_pids: Optional[Set[int]] = None,
) -> int:
    """Applies transition-cached cgroup2 CPU/IO/memory QoS and safe zram reclaim without stutters."""
    fg_cgs = {cg for pid in focused_pids if (cg := _proc_cgroup_dir(pid)) is not None}
    comp_cgs = {cg for pid in (compositor_pids or set()) if (cg := _proc_cgroup_dir(pid)) is not None}
    guard_cgs = {cg for pid in (guard_pids or set()) if (cg := _proc_cgroup_dir(pid)) is not None}
    bg_cgs = {cg for pid in bg_pids if (cg := _proc_cgroup_dir(pid)) is not None} - (fg_cgs | comp_cgs | guard_cgs)

    fg_mem_low = "402653184" if game_active else "268435456"
    for cg in fg_cgs:
        _write_cg_cached(cg, "cpu.weight", "400")
        _write_cg_cached(cg, "memory.low", fg_mem_low)
        _write_cg_cached(cg, "io.weight", "500")

    # Keep the desktop compositor responsive and out of slow swap so closing giant apps never freezes input.
    for cg in comp_cgs - fg_cgs:
        _write_cg_cached(cg, "cpu.weight", "450")
        _write_cg_cached(cg, "memory.low", "134217728")
        _write_cg_cached(cg, "io.weight", "500")

    # Protected/audio/closing apps stay snappy during shutdown or playback.
    for cg in guard_cgs - fg_cgs - comp_cgs:
        _write_cg_cached(cg, "cpu.weight", "200")
        _write_cg_cached(cg, "io.weight", "200")

    reclaimed_cgs = 0
    # Never reclaim when zram >= 72%, HDD I/O is stalling (io_psi >= 12), game is active, or pressure is below CRITICAL.
    zram_limit = 72.0
    can_reclaim_to_zram = (
        not pause_reclaim
        and not game_active
        and io_psi_some10 < 12.0
        and pressure_level == "CRITICAL"
        and zram_used_pct < zram_limit
    )
    chunk = "4M" if zram_used_pct >= 60.0 else "8M"
    cooldown = 10.0 if (crash_prevent and pressure_level == "CRITICAL") else 14.0
    psi_cap = 6.0 if (crash_prevent and pressure_level == "CRITICAL") else 4.0
    now = time.monotonic()
    for cg in bg_cgs:
        # Moderately throttle background app CPU/IO weight without starving essential background tasks.
        _write_cg_cached(cg, "cpu.weight", "35")
        _write_cg_cached(cg, "memory.low", "0")
        _write_cg_cached(cg, "io.weight", "50")
        if can_reclaim_to_zram and (now - _RECLAIM_COOLDOWN_TS.get(cg, 0.0)) >= cooldown:
            if _cg_mem_pressure_some10(cg) < psi_cap:
                mr = cg / "memory.reclaim"
                if mr.exists():
                    try:
                        mr.write_text(chunk, encoding="utf-8")
                        _RECLAIM_COOLDOWN_TS[cg] = now
                        reclaimed_cgs += 1
                    except OSError:
                        pass
    return reclaimed_cgs


def auto_crash_prevent(
    cfg: Dict[str, Any],
    pressure: Dict[str, Any],
    grouped: Dict[str, List[Dict[str, Any]]],
    focused_label: Optional[str],
    audio_labels: Set[str],
    protected: Set[str],
    cpu_pcts: Dict[int, float],
    state: Dict[str, Any],
    crisis_streak: int,
    now: float,
    last_relief_ts: float,
) -> Tuple[int, float, Optional[str]]:
    """Non-destructive anti-hang guard: heals stopped processes and clears memory pressure without killing tabs."""
    if not cfg.get("crash_prevent_enabled", True):
        return 0, last_relief_ts, None

    frozen_pids = {int(x["pid"]) for x in state.get("frozen", [])}
    healed = 0
    for plist in grouped.values():
        for p in plist:
            if p.get("state") == "T" and p["pid"] not in frozen_pids:
                try:
                    os.kill(int(p["pid"]), signal.SIGCONT)
                    healed += 1
                except OSError:
                    pass

    is_crisis = pressure.get("avail_pct", 100.0) < 10.0 or pressure.get("psi_mem_full10", 0.0) >= 15.0
    if not is_crisis and healed == 0:
        return 0, last_relief_ts, None

    streak = crisis_streak + (1 if is_crisis else 0)
    if healed == 0 and (streak < 2 or (now - last_relief_ts) < 25.0):
        return streak, last_relief_ts, None

    # Gently release background cgroup protection into zram (only below safe ceiling) instead of killing renderers.
    fg_pids = {p["pid"] for p in grouped.get(focused_label, [])}
    bg_pids = {
        p["pid"]
        for lbl, plist in grouped.items()
        if lbl != focused_label and lbl not in audio_labels and lbl not in protected
        for p in plist
    }
    reclaimed = 0
    if is_crisis and float(pressure.get("zram_used_pct", 0.0)) < 74.0:
        reclaimed = focus_ram_and_reclaim(
            fg_pids,
            bg_pids,
            "CRITICAL",
            zram_used_pct=float(pressure.get("zram_used_pct", 0.0)),
            crash_prevent=True,
        )

    if healed == 0 and reclaimed == 0:
        return streak, last_relief_ts, None

    msg = (
        f"Healed {healed} stalled procs safely (zero tabs killed)"
        if healed
        else f"Shielded {reclaimed} background cgroups into zram safely (zero tabs killed)"
    )
    shields = list(state.get("crash_shields", []))
    shields.append({"ts": time.strftime("%H:%M:%S"), "epoch": round(time.time(), 3), "msg": msg})
    state["crash_shields"] = shields[-6:]
    save_state(state)
    print(f"[RAM++] Anti-Hang Shield: {msg}", flush=True)
    return 0, now, msg


def get_power_profile() -> Optional[str]:
    if not shutil.which("powerprofilesctl"):
        return None
    try:
        return subprocess.check_output(["powerprofilesctl", "get"], text=True, stderr=subprocess.DEVNULL, timeout=1.0).strip()
    except Exception:
        return None


def set_power_profile(mode: str) -> bool:
    if not mode or not shutil.which("powerprofilesctl"):
        return False
    try:
        return subprocess.run(["powerprofilesctl", "set", mode], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5).returncode == 0
    except Exception:
        return False


_IOPRIO_SYSCALL_NR = {"x86_64": 251, "amd64": 251, "aarch64": 30}.get(platform.machine().lower())
try:
    _LIBC = ctypes.CDLL("libc.so.6", use_errno=True) if _IOPRIO_SYSCALL_NR else None
except OSError:
    _LIBC = None


def _ioprio_value(background: Optional[bool]) -> int:
    """Encodes Linux Best-Effort ioprio value without ever using IDLE (-c 3) to prevent RESULT_CODE_HUNG."""
    prio = 4 if background is None else (6 if background else 1)
    return (2 << 13) | prio


def set_io_class(pids: List[int], background: Optional[bool]) -> None:
    """Sets Best-Effort I/O priority via direct ioprio_set syscall (0 forks) with ionice fallback."""
    if not pids:
        return
    val = _ioprio_value(background)
    fallback_pids: List[int] = []
    if _LIBC is not None and _IOPRIO_SYSCALL_NR is not None:
        for pid in pids:
            try:
                if _LIBC.syscall(_IOPRIO_SYSCALL_NR, 1, int(pid), val) != 0 and ctypes.get_errno() != 3:
                    fallback_pids.append(pid)
            except Exception:
                fallback_pids.append(pid)
    else:
        fallback_pids = list(pids)
    if not fallback_pids or not shutil.which("ionice"):
        return
    prio = val & 0x1FFF
    args = ["ionice", "-c", "2", "-n", str(prio)]
    for pid in fallback_pids:
        subprocess.run([*args, "-p", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def restore_game_processes(game_pids: List[int]) -> None:
    """Drops minimized/backgrounded game processes back to standard priority so focused browsers stay lag-free."""
    if not game_pids:
        return
    set_io_class(game_pids, background=None)
    for pid in game_pids:
        try:
            os.setpriority(os.PRIO_PROCESS, pid, 0)
        except OSError:
            if shutil.which("renice"):
                subprocess.run(["renice", "-n", "0", "-p", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def boost_game_processes(game_pids: List[int], nice_val: int) -> None:
    set_io_class(game_pids, background=False)
    for pid in game_pids:
        if nice_val < 0:
            try:
                os.setpriority(os.PRIO_PROCESS, pid, nice_val)
            except OSError:
                if shutil.which("renice"):
                    subprocess.run(["renice", "-n", str(nice_val), "-p", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def compute_pressure_snapshot() -> Dict[str, Any]:
    mem = read_meminfo()
    psi_mem = read_psi("memory")
    psi_io = read_psi("io")
    swap = read_swap_stats()

    total_kb = max(1, mem.get("MemTotal", 1))
    avail_kb = mem.get("MemAvailable", 0)
    avail_pct = round(avail_kb * 100.0 / total_kb, 1)
    used_kb = max(0, total_kb - avail_kb)

    # Effective usable RAM capacity accounting for live zram compression gain
    zram_saved_kb = max(0, swap["zram_orig_kb"] - swap["zram_mem_kb"])
    zram_saved_mb = zram_saved_kb // 1024
    used_mb = used_kb // 1024
    ram_saved_pct = round(zram_saved_mb * 100.0 / max(1, used_mb + zram_saved_mb), 1)
    effective_total_kb = total_kb + zram_saved_kb
    effective_multiplier = round(effective_total_kb / total_kb, 2)

    if avail_pct < 12.0 or psi_mem["full_avg10"] >= 12.0 or psi_mem["some_avg10"] >= 25.0:
        level = "CRITICAL"
    elif avail_pct < 24.0 or psi_mem["some_avg10"] >= 6.0 or swap["disk_swap_used_kb"] > 262144:
        level = "ELEVATED"
    else:
        level = "NORMAL"

    return {
        "level": level,
        "total_mb": total_kb // 1024,
        "used_mb": used_mb,
        "avail_mb": avail_kb // 1024,
        "avail_pct": avail_pct,
        "cached_mb": mem.get("Cached", 0) // 1024,
        "zram_orig_mb": swap["zram_orig_kb"] // 1024,
        "zram_compr_mb": swap["zram_compr_kb"] // 1024,
        "zram_mem_mb": swap["zram_mem_kb"] // 1024,
        "zram_saved_mb": zram_saved_mb,
        "ram_saved_pct": ram_saved_pct,
        "zram_total_mb": swap.get("zram_total_kb", 0) // 1024,
        "zram_used_pct": swap.get("zram_used_pct", 0.0),
        "zram_ratio": swap["zram_ratio"],
        "zram_algo": swap["zram_algo"],
        "disk_swap_used_mb": swap["disk_swap_used_kb"] // 1024,
        "disk_swap_total_mb": swap["disk_swap_total_kb"] // 1024,
        "effective_total_mb": effective_total_kb // 1024,
        "effective_multiplier": effective_multiplier,
        "psi_mem_some10": psi_mem["some_avg10"],
        "psi_mem_full10": psi_mem["full_avg10"],
        "psi_io_some10": psi_io["some_avg10"],
        "psi_io_full10": psi_io["full_avg10"],
        "kernel": detect_kernel_tuning_status(swap=swap, max_age=60.0),
    }


def session_savings(pressure: Dict[str, Any], state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Computes physical RAM savings percentage from zram + session availability delta since turn-on."""
    st = state if state is not None else load_state()
    base = st.get("baseline") or {}
    saved_mb = int(pressure.get("zram_saved_mb", 0))
    saved_pct = float(pressure.get("ram_saved_pct", 0.0))
    base_avail = int(base.get("avail_mb", pressure.get("avail_mb", 0)))
    base_saved = int(base.get("zram_saved_mb", saved_mb))
    return {
        "saved_pct": saved_pct,
        "saved_mb": saved_mb,
        "avail_delta_mb": int(pressure.get("avail_mb", 0)) - base_avail,
        "extra_zram_mb": saved_mb - base_saved,
    }


def apply_sober_profile(profile: str) -> str:
    if SOBER_CONFIG_FILE.exists():
        raw_lines = SOBER_CONFIG_FILE.read_text(encoding="utf-8").splitlines()
        header = [l for l in raw_lines if l.lstrip().startswith("//")]
        body = "\n".join(l for l in raw_lines if not l.lstrip().startswith("//"))
        try:
            scfg = json.loads(body)
        except Exception:
            scfg = {}

        scfg["use_opengl"] = False
        scfg["enable_gamemode"] = False
        scfg["enable_hidpi"] = False
        ff = scfg.setdefault("fflags", {})
        ff["DFFlagTextureQualityOverrideEnabled"] = "True"
        ff["DFIntTextureQualityOverride"] = "1"
        ff["FIntDebugForceMSAASamples"] = "0"
        ff["FFlagFastGPULightCulling3"] = "True"
        ff["FFlagRenderOptimizedShadows"] = "True"
        ff["FFlagEnableReducedLatency"] = "True"

        if profile == "fps":
            scfg["graphics_optimization_mode"] = "efficiency"
            ff["DFIntTaskSchedulerTargetFps"] = "45"
        else:
            scfg["graphics_optimization_mode"] = "balanced"
            ff["DFIntTaskSchedulerTargetFps"] = "60"

        out_text = ("\n".join(header) + "\n" if header else "") + json.dumps(scfg, indent=4) + "\n"
        SOBER_CONFIG_FILE.write_text(out_text, encoding="utf-8")

    if SOBER_XML_FILE.exists():
        xml = SOBER_XML_FILE.read_text(encoding="utf-8")
        xml_new = re.sub(
            r'<bool name="Fullscreen">(?:true|false)</bool>',
            '<bool name="Fullscreen">true</bool>',
            xml,
        )
        if xml_new != xml:
            SOBER_XML_FILE.write_text(xml_new, encoding="utf-8")

    if profile == "fps" and SOBER_FRM_FILE.exists():
        lines = SOBER_FRM_FILE.read_text(encoding="utf-8").splitlines()
        updated = []
        changed = False
        for line in lines:
            parts = line.split()
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit() and int(parts[0]) > 100 and int(parts[1]) > 10:
                updated.append(f"{parts[0]} 10")
                changed = True
            else:
                updated.append(line)
        if changed:
            SOBER_FRM_FILE.write_text("\n".join(updated) + "\n", encoding="utf-8")

    return profile


def collect_freeze_targets(
    cfg: Dict[str, Any],
    procs: Optional[List[Dict[str, Any]]] = None,
    focused_label: Optional[str] = None,
    audio_pids: Optional[Set[int]] = None,
    exclude_pids: Optional[Set[int]] = None,
) -> List[Dict[str, Any]]:
    """Returns unfocused, silent, unprotected managed-app process records safe to freeze."""
    procs = procs if procs is not None else scan_user_procs()
    if focused_label is None:
        fpid = get_focused_pid()
        if fpid:
            focused_label = next((match_app_label(p, cfg) for p in procs if p["pid"] == fpid), None)
    if audio_pids is None:
        audio_pids = get_audio_active_pids() if cfg.get("audio_safe_guard", True) else set()
    protected = set(cfg.get("protected_labels", []))
    excluded = exclude_pids or set()

    audio_labels = {match_app_label(p, cfg) for p in procs if p["pid"] in audio_pids}
    targets: List[Dict[str, Any]] = []
    for p in procs:
        if p["pid"] in excluded:
            continue
        label = match_app_label(p, cfg)
        if not label or label == focused_label or label in audio_labels or label in protected:
            continue
        targets.append({**p, "label": label})
    return targets


def freeze_records(records: List[Dict[str, Any]], reason: str, state: Dict[str, Any]) -> int:
    frozen_map: Dict[int, Dict[str, Any]] = {int(x["pid"]): x for x in state.get("frozen", [])}
    newly = 0
    for rec in records:
        pid = int(rec["pid"])
        if pid in frozen_map:
            continue
        try:
            os.kill(pid, signal.SIGSTOP)
            frozen_map[pid] = {
                "pid": pid,
                "starttime": int(rec["starttime"]),
                "comm": rec["comm"],
                "label": rec["label"],
                "reason": reason,
                "ts": round(time.time(), 1),
            }
            newly += 1
        except OSError:
            continue
    state["frozen"] = list(frozen_map.values())
    return newly


def wake_pids(pids: Set[int], state: Dict[str, Any]) -> int:
    kept: List[Dict[str, Any]] = []
    woken = 0
    for item in state.get("frozen", []):
        pid = int(item["pid"])
        if pid in pids:
            info = get_proc_info(pid)
            if info and info["starttime"] == int(item["starttime"]):
                try:
                    os.kill(pid, signal.SIGCONT)
                    woken += 1
                except OSError:
                    pass
        else:
            kept.append(item)
    state["frozen"] = kept
    return woken


def wake_label(label: str, state: Optional[Dict[str, Any]] = None) -> int:
    st = state if state is not None else load_state()
    target_pids = {int(x["pid"]) for x in st.get("frozen", []) if x.get("label") == label}
    if not target_pids:
        return 0
    woken = wake_pids(target_pids, st)
    save_state(st)
    return woken


def pause_background_services(cfg: Dict[str, Any], state: Dict[str, Any]) -> int:
    paused: List[str] = list(state.get("paused_services", []))
    newly = 0
    for unit in cfg.get("pause_user_services", []):
        if unit in paused:
            continue
        if is_user_service_active(unit):
            res = subprocess.run(["systemctl", "--user", "stop", unit], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode == 0:
                paused.append(unit)
                newly += 1
    state["paused_services"] = paused
    return newly


def restore_paused_services(state: Dict[str, Any]) -> int:
    restarted = 0
    for unit in state.get("paused_services", []):
        res = subprocess.run(["systemctl", "--user", "start", unit], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if res.returncode == 0:
            restarted += 1
    state["paused_services"] = []
    return restarted


def set_cinnamon_animations(enabled: bool) -> Optional[str]:
    if "cinnamon" not in os.environ.get("XDG_CURRENT_DESKTOP", "").lower() or not shutil.which("gsettings"):
        return None
    try:
        prev = subprocess.check_output(
            ["gsettings", "get", "org.cinnamon.desktop.interface", "enable-animations"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=1.0,
        ).strip()
        target = "true" if enabled else "false"
        if prev != target:
            subprocess.run(
                ["gsettings", "set", "org.cinnamon.desktop.interface", "enable-animations", target],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        return prev
    except Exception:
        return None


def deactivate_all(cfg: Dict[str, Any], state: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
    st = state if state is not None else load_state()
    if not st:
        return {"resumed": 0, "restarted": 0}
    all_pids = {int(x["pid"]) for x in st.get("frozen", [])}
    resumed = wake_pids(all_pids, st)
    boosted_pids = [int(p) for p in st.get("boosted_pids", []) if isinstance(p, int) or str(p).isdigit()]
    if boosted_pids:
        restore_game_processes(boosted_pids)
    restarted = restore_paused_services(st)
    prev_anim = st.get("prev_animations")
    if prev_anim in ("true", "false") and shutil.which("gsettings"):
        subprocess.run(
            ["gsettings", "set", "org.cinnamon.desktop.interface", "enable-animations", prev_anim],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    prev_pwr = st.get("prev_power_profile")
    if prev_pwr:
        set_power_profile(str(prev_pwr))
    was_gameboost = bool(st.get("gameboost_active"))
    clear_state()
    if was_gameboost:
        send_notice(cfg, "GameBoost Disabled", f"Resumed {resumed} apps, restarted {restarted} services.")
    return {"resumed": resumed, "restarted": restarted}


def summarize_apps(cfg: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    cfg = cfg or load_config()
    st = load_state()
    frozen_pids = {int(x["pid"]) for x in st.get("frozen", [])}
    procs = scan_user_procs()
    procs_by_pid = {p["pid"]: p for p in procs}
    win_info = get_focused_window_info()
    focused_label = match_window_label(win_info, cfg, procs_by_pid)
    audio_pids = get_audio_active_pids()
    protected = set(cfg.get("protected_labels", []))

    grouped: Dict[str, Dict[str, Any]] = {}
    for p in procs:
        label = match_app_label(p, cfg)
        if not label:
            continue
        g = grouped.setdefault(
            label,
            {
                "label": label,
                "pids": [],
                "rss_kb": 0,
                "swap_kb": 0,
                "frozen": False,
                "focused": label == focused_label,
                "playing_audio": False,
                "protected": label in protected,
            },
        )
        g["pids"].append(p["pid"])
        g["rss_kb"] += p["rss_kb"]
        g["swap_kb"] += p["swap_kb"]
        if p["pid"] in frozen_pids or p["state"] == "T":
            g["frozen"] = True
        if p["pid"] in audio_pids:
            g["playing_audio"] = True

    return sorted(grouped.values(), key=lambda x: x["rss_kb"] + x["swap_kb"], reverse=True)


class _FocusWatcher:
    """Zero-polling X11 _NET_ACTIVE_WINDOW listener using `xprop -spy` (~0% idle CPU, ~1ms wake)."""

    def __init__(self) -> None:
        self.event = threading.Event()
        self.latest_wid: Optional[str] = None
        self._proc: Optional[subprocess.Popen] = None
        self._stop = False

    def start(self) -> None:
        if not shutil.which("xprop") or not os.environ.get("DISPLAY"):
            return
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self) -> None:
        while not self._stop:
            started_at = time.monotonic()
            try:
                self._proc = subprocess.Popen(
                    ["xprop", "-spy", "-root", "_NET_ACTIVE_WINDOW"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
                assert self._proc.stdout is not None
                for line in self._proc.stdout:
                    if self._stop:
                        break
                    if "window id #" in line:
                        wid = line.split("window id #")[-1].strip().split()[0]
                        self.latest_wid = wid if wid and wid != "0x0" else None
                        self.event.set()
            except Exception:
                pass
            finally:
                if self._proc and self._proc.poll() is None:
                    self._proc.terminate()
            if not self._stop:
                time.sleep(15.0 if (time.monotonic() - started_at) < 1.0 else 2.0)

    def stop(self) -> None:
        self._stop = True
        self.event.set()
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()


class RamPlusDaemon:
    """Continuous macOS-style cgroup2 QoS, Focus-Wake, Memory Pressure, and GameBoost daemon."""

    def __init__(self) -> None:
        self.running = True
        self._last_ticks: Dict[int, Tuple[int, float]] = {}
        self._label_last_active: Dict[str, float] = {}
        self._audio_pids_cache: Set[int] = set()
        self._audio_cache_ts: float = 0.0
        self._last_synced_profile: Optional[str] = None
        self._boosted_once_pids: Set[int] = set()
        self._io_tier: Dict[int, str] = {}
        self._launch_boost_until: Dict[str, float] = {}
        self._closing_until: Dict[str, float] = {}
        self._prev_label_rss: Dict[str, int] = {}
        self._prev_label_counts: Dict[str, int] = {}
        self._label_pids: Dict[str, Set[int]] = {}
        self._compositor_pids: Set[int] = set()
        self._prev_focused_label: Optional[str] = None
        self._reclaim_pause_until: float = 0.0
        self._prewarm_thread: Optional[threading.Thread] = None
        self._prewarm_abort: bool = False
        self._clk_tck = float(os.sysconf("SC_CLK_TCK"))
        self.habits = HabitTracker()
        self._focus_watcher = _FocusWatcher()

    def _start_async_prewarm(
        self,
        preferred_labels: List[str],
        cfg: Dict[str, Any],
        force: bool = False,
        max_total_mb: int = 240,
    ) -> None:
        if self._prewarm_thread and self._prewarm_thread.is_alive():
            return
        self._prewarm_abort = False
        extra = dict(self.habits.data.get("exe_paths", {}))

        def _worker() -> None:
            warmed: List[str] = []
            prewarm_app_binaries(
                max_total_mb=max_total_mb,
                preferred_labels=preferred_labels,
                warmed_out=warmed,
                extra_paths=extra,
                cfg=cfg,
                force=force,
                should_abort=lambda: self._prewarm_abort or not self.running,
            )
            if warmed:
                st = load_state()
                st["prewarmed_apps"] = warmed
                save_state(st)

        self._prewarm_thread = threading.Thread(target=_worker, daemon=True)
        self._prewarm_thread.start()

    def _compute_app_cpu_pct(self, procs: List[Dict[str, Any]], now: float) -> Dict[int, float]:
        pct_map: Dict[int, float] = {}
        alive: Set[int] = set()
        for p in procs:
            pid = p["pid"]
            alive.add(pid)
            ticks = p["cpu_ticks"]
            prev = self._last_ticks.get(pid)
            if prev is not None:
                dt = now - prev[1]
                if dt > 0.1:
                    pct_map[pid] = max(0.0, (ticks - prev[0]) / self._clk_tck / dt * 100.0)
            self._last_ticks[pid] = (ticks, now)
        for stale in list(self._last_ticks):
            if stale not in alive:
                self._last_ticks.pop(stale, None)
        return pct_map

    def _get_audio_pids(self, cfg: Dict[str, Any], now: float) -> Set[int]:
        if not cfg.get("audio_safe_guard", True):
            return set()
        if (now - self._audio_cache_ts) >= 15.0:
            self._audio_pids_cache = get_audio_active_pids()
            self._audio_cache_ts = now
        return self._audio_pids_cache

    def _self_clean(self, now: float, active_labels: Set[str]) -> None:
        """Prunes dead cache entries and trims fragmented glibc heap without restarting."""
        for cg in list(_RECLAIM_COOLDOWN_TS):
            if not cg.exists():
                _RECLAIM_COOLDOWN_TS.pop(cg, None)
        for key in list(_CG_WRITE_CACHE):
            if not key[0].exists():
                _CG_WRITE_CACHE.pop(key, None)
        for path in list(_WARMED_CACHE_TS):
            if (now - _WARMED_CACHE_TS[path]) > 1800.0:
                _WARMED_CACHE_TS.pop(path, None)
        for wid in list(_WIN_INFO_CACHE):
            if (now - _WIN_INFO_CACHE[wid][0]) > 120.0:
                _WIN_INFO_CACHE.pop(wid, None)
        for lbl in list(self._label_last_active):
            if lbl not in active_labels and (time.time() - self._label_last_active[lbl]) > 3600.0:
                self._label_last_active.pop(lbl, None)
        gc.collect()
        if _LIBC is not None and hasattr(_LIBC, "malloc_trim"):
            try:
                _LIBC.malloc_trim(0)
            except Exception:
                pass

    def _wake_label_with_habits(
        self,
        label: str,
        state: Dict[str, Any],
        cfg: Dict[str, Any],
        source: str,
    ) -> int:
        frozen_for_lbl = [x for x in state.get("frozen", []) if x.get("label") == label]
        if not frozen_for_lbl:
            return 0
        wall_now = time.time()
        earliest = min((float(x.get("ts", wall_now)) for x in frozen_for_lbl), default=wall_now)
        napped_sec = max(0.0, wall_now - earliest)
        was_app_nap = any(x.get("reason") == "app_nap" for x in frozen_for_lbl)
        woken = wake_label(label, state)
        if woken:
            self._label_last_active[label] = wall_now
            if was_app_nap:
                new_idle = self.habits.record_wake(label, napped_sec, float(cfg.get("app_nap_idle_seconds", 45)))
                print(
                    f"[RAM++] {source} {label} ({woken} procs after {int(napped_sec)}s; idle={int(new_idle)}s)",
                    flush=True,
                )
            else:
                print(f"[RAM++] {source} {label} ({woken} procs)", flush=True)
        return woken

    def _wake_new_launchers(
        self,
        new_pids: Set[int],
        procs_by_pid: Optional[Dict[int, Dict[str, Any]]],
        state: Dict[str, Any],
        cfg: Dict[str, Any],
        now: Optional[float] = None,
    ) -> None:
        frozen_labels = {x.get("label") for x in state.get("frozen", []) if x.get("label")}
        wall_now = time.time()
        mono_now = time.monotonic() if now is None else now
        launched_labels: List[str] = []
        boost_pids: List[int] = []
        for new_pid in new_pids:
            pinfo = procs_by_pid.get(new_pid) if procs_by_pid is not None else get_proc_info(new_pid)
            if not pinfo or pinfo.get("comm") in SHELL_WRAPPER_COMMS:
                continue
            label = match_app_label(pinfo, cfg)
            cmd = pinfo.get("cmdline") or ""
            is_appimage = ".AppImage" in cmd or "/tmp/.mount_" in cmd
            if label:
                self._label_last_active[label] = wall_now
                self._launch_boost_until[label] = mono_now + 6.0
                launched_labels.append(label)
                boost_pids.append(new_pid)
                self._io_tier[new_pid] = "fg"
                if label in frozen_labels:
                    self._wake_label_with_habits(label, state, cfg, "Launcher-Woke")
                    frozen_labels.discard(label)
            elif is_appimage:
                boost_pids.append(new_pid)
                self._io_tier[new_pid] = "fg"
                for tok in cmd.split():
                    if tok.endswith(".AppImage"):
                        launched_labels.append(_match_host_label_for_appimage(Path(tok), cfg))
                        break
        if boost_pids:
            set_io_class(boost_pids, background=False)
        if launched_labels and cfg.get("prewarm_apps_enabled", True):
            self._start_async_prewarm(launched_labels, cfg, force=False, max_total_mb=160)

    def _focus_wake_pass(
        self,
        focused_label: Optional[str],
        focused_pid: Optional[int],
        state: Dict[str, Any],
        cfg: Dict[str, Any],
    ) -> None:
        if focused_label:
            self.habits.record_focus(focused_label)
            self._label_last_active[focused_label] = time.time()
            if any(x.get("label") == focused_label for x in state.get("frozen", [])):
                self._wake_label_with_habits(focused_label, state, cfg, "Focus-Woke")
        elif focused_pid and any(int(x["pid"]) == focused_pid for x in state.get("frozen", [])):
            woken = wake_pids({focused_pid}, state)
            if woken:
                save_state(state)

    def run(self) -> None:
        cfg = load_config()
        state = load_state()
        procs = scan_user_procs()
        if state.get("frozen") or state.get("paused_services"):
            deactivate_all(cfg, state)
        for p in procs:
            if p["state"] == "T" and match_app_label(p, cfg):
                try:
                    os.kill(p["pid"], signal.SIGCONT)
                except OSError:
                    pass
        # Reset any leftover processes from older versions out of IDLE (-c 3) I/O starvation on boot
        managed_pids = [p["pid"] for p in procs if match_app_label(p, cfg)]
        if managed_pids:
            set_io_class(managed_pids, background=None)

        def _stop(_sig, _frame):
            self.running = False
            self._focus_watcher.stop()

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)
        atexit.register(lambda: (self._focus_watcher.stop(), self.habits.maybe_save(force=True), deactivate_all(load_config())))

        self._focus_watcher.start()
        print("[RAM++] Engine started (xprop-spy ~0% CPU + Power/IO QoS + Crash Shield + Pre-Warm).", flush=True)
        last_heavy_scan = 0.0
        last_prewarm = 0.0
        last_clean = time.monotonic()
        gb_lost_focus_since: Optional[float] = None
        crisis_streak = 0
        last_relief_ts = 0.0
        prev_fast_pids: Set[int] = set()
        last_wid: Optional[str] = None
        last_win_info: Dict[str, Any] = {}
        cached_procs_by_pid: Dict[int, Dict[str, Any]] = {}
        eff_poll_sec = 2.0

        while self.running:
            now = time.monotonic()
            cfg = load_config()
            if not cfg.get("engine_enabled", True):
                st = load_state()
                if st.get("frozen") or st.get("paused_services") or st.get("gameboost_active") or st.get("baseline"):
                    deactivate_all(cfg, st)
                time.sleep(3.0)
                continue

            state = load_state()

            # Use event-driven xprop -spy wid directly (zero periodic xprop forks)
            wid = self._focus_watcher.latest_wid if self._focus_watcher._proc else get_active_window_id()
            if wid != last_wid or "not responding" in (last_win_info.get("wm_name") or ""):
                last_win_info = get_focused_window_info(wid)
                last_wid = wid
            focused_label = match_window_label(last_win_info, cfg, cached_procs_by_pid or None)

            # Adaptive PID check on focus events or every eff_poll_sec (never 0.4s spin)
            try:
                cur_pid_nums = {int(e.name) for e in os.scandir("/proc") if e.name.isdigit()}
            except OSError:
                cur_pid_nums = set()
            if prev_fast_pids:
                new_pids = cur_pid_nums - prev_fast_pids
                if new_pids:
                    self._wake_new_launchers(new_pids, None, state, cfg, now)
                gone_pids = prev_fast_pids - cur_pid_nums
                if gone_pids:
                    closing_boost_pids: List[int] = []
                    for lbl, tracked in list(self._label_pids.items()):
                        lost = gone_pids & tracked
                        if lost and (self._prev_label_rss.get(lbl, 0) >= 81920 or lbl == self._prev_focused_label):
                            self._reclaim_pause_until = max(self._reclaim_pause_until, now + 6.0)
                            self._closing_until[lbl] = max(self._closing_until.get(lbl, 0.0), now + 8.0)
                            closing_boost_pids.extend(pid for pid in (tracked & cur_pid_nums))
                    if closing_boost_pids:
                        set_io_class(closing_boost_pids + list(self._compositor_pids), background=False)
            prev_fast_pids = cur_pid_nums
            if focused_label:
                self._prev_focused_label = focused_label
            self._focus_wake_pass(focused_label, last_win_info.get("pid"), state, cfg)

            if (now - last_heavy_scan) < eff_poll_sec:
                self._focus_watcher.event.clear()
                self._focus_watcher.event.wait(timeout=min(2.0, max(0.25, eff_poll_sec - (now - last_heavy_scan))))
                continue
            last_heavy_scan = now

            procs = scan_user_procs()
            procs_by_pid = {p["pid"]: p for p in procs}
            cached_procs_by_pid = procs_by_pid
            prev_fast_pids = set(procs_by_pid)
            if wid != last_wid:
                last_win_info = get_focused_window_info(wid)
                last_wid = wid
            focused_label = match_window_label(last_win_info, cfg, procs_by_pid)
            self._focus_wake_pass(focused_label, last_win_info.get("pid"), state, cfg)

            cpu_pcts = self._compute_app_cpu_pct(procs, now)
            audio_pids = self._get_audio_pids(cfg, now)
            protected = set(cfg.get("protected_labels", []))
            pressure = compute_pressure_snapshot()
            if "baseline" not in state:
                state["baseline"] = {
                    "avail_mb": pressure["avail_mb"],
                    "used_mb": pressure["used_mb"],
                    "zram_saved_mb": pressure["zram_saved_mb"],
                    "ts": round(time.time(), 1),
                }
                save_state(state)
            game_names, game_pids = detect_running_games(procs, cfg)
            game_pid_set = set(game_pids)
            if state.get("games_running", []) != game_names:
                state["games_running"] = game_names
                save_state(state)

            # Adaptive poll backoff: 8s calm, 4s moderate, 2s critical/gaming
            base_poll = max(2.0, float(cfg.get("poll_interval_seconds", 2.0)))
            if game_pids or pressure["level"] == "CRITICAL":
                eff_poll_sec = base_poll
            elif pressure["level"] == "ELEVATED":
                eff_poll_sec = max(4.0, base_poll)
            else:
                eff_poll_sec = max(8.0, base_poll)

            # Async IO-safe Smart Pre-Warm: populate Page Cache when RAM has >=18% headroom and HDD I/O is quiet
            if (
                not game_pids
                and cfg.get("prewarm_apps_enabled", True)
                and pressure["avail_pct"] >= 18.0
                and pressure.get("psi_io_some10", 0.0) < 5.0
                and pressure.get("disk_swap_used_mb", 0) < 64
                and now >= self._reclaim_pause_until
                and (now - last_prewarm) >= 90.0
            ):
                self._start_async_prewarm(
                    self.habits.ordered_prewarm_labels(focused_label),
                    cfg,
                    force=False,
                    max_total_mb=240,
                )
                last_prewarm = now

            # Group managed app processes + protect desktop compositor/WM so closing heavy apps never freezes UI
            grouped: Dict[str, List[Dict[str, Any]]] = {}
            compositor_pids: Set[int] = set()
            audio_labels: Set[str] = set()
            busy_labels: Set[str] = set()
            idle_thresh = float(cfg.get("app_nap_active_cpu_pct", 8.0))
            for p in procs:
                if p["comm"] in COMPOSITOR_COMMS:
                    compositor_pids.add(p["pid"])
                if p["pid"] in game_pid_set:
                    continue
                label = match_app_label(p, cfg)
                if not label:
                    continue
                grouped.setdefault(label, []).append(p)
                if p["pid"] in audio_pids:
                    audio_labels.add(label)
                if cpu_pcts.get(p["pid"], 0.0) >= idle_thresh:
                    busy_labels.add(label)

            # Detect closing/shrinking heavy apps and grant immediate teardown priority + reclaim pause
            cur_label_rss: Dict[str, int] = {
                lbl: sum(p.get("rss_kb", 0) for p in plist) for lbl, plist in grouped.items()
            }
            cur_label_counts: Dict[str, int] = {lbl: len(plist) for lbl, plist in grouped.items()}
            for lbl, prev_rss in self._prev_label_rss.items():
                cur_rss = cur_label_rss.get(lbl, 0)
                prev_cnt = self._prev_label_counts.get(lbl, 0)
                cur_cnt = cur_label_counts.get(lbl, 0)
                shrinking_heavy = prev_rss >= 102400 and (
                    cur_rss == 0 or (prev_rss - cur_rss) >= 81920 or (prev_cnt >= 3 and cur_cnt <= prev_cnt * 0.7)
                )
                if shrinking_heavy:
                    self._reclaim_pause_until = max(self._reclaim_pause_until, now + 6.0)
                    if cur_rss > 0:
                        self._closing_until[lbl] = max(self._closing_until.get(lbl, 0.0), now + 8.0)
            self._prev_label_rss = cur_label_rss
            self._prev_label_counts = cur_label_counts
            self._label_pids = {lbl: {p["pid"] for p in plist} for lbl, plist in grouped.items()}
            self._compositor_pids = compositor_pids
            self._closing_until = {lbl: ts for lbl, ts in self._closing_until.items() if ts > now}
            self._launch_boost_until = {lbl: ts for lbl, ts in self._launch_boost_until.items() if ts > now}
            closing_labels = set(self._closing_until)
            launching_labels = set(self._launch_boost_until)
            if closing_labels or game_pids:
                self._prewarm_abort = True

            wall_now = time.time()
            for label in grouped:
                if label == focused_label or label in audio_labels or label in busy_labels or label in protected:
                    self._label_last_active[label] = wall_now
                elif label not in self._label_last_active:
                    self._label_last_active[label] = wall_now

            # 1. GameBoost auto-trigger with 6s debounce when losing focus (stops 2s ON/OFF flap storms)
            auto_gb = cfg.get("auto_gameboost_enabled", True)
            manual_gb = bool(state.get("manual_gameboost"))
            focused_is_game = bool(game_pids) and (manual_gb or is_game_window_focused(last_win_info, game_pid_set, cfg))
            gb_want = bool(game_pids and auto_gb and focused_is_game) or manual_gb
            if gb_want:
                gb_lost_focus_since = None
                gb_active = True
            elif state.get("gameboost_active") and game_pids and auto_gb and not manual_gb:
                if gb_lost_focus_since is None:
                    gb_lost_focus_since = now
                gb_active = (now - gb_lost_focus_since) < 6.0
            else:
                gb_lost_focus_since = None
                gb_active = False

            if gb_active:
                was_active = bool(state.get("gameboost_active"))
                state["gameboost_active"] = True
                state["games"] = game_names or ["Manual GameBoost"]
                state["boosted_pids"] = game_pids
                if not was_active:
                    state["activated_at"] = wall_now
                    if cfg.get("disable_desktop_animations_in_game", True):
                        state["prev_animations"] = set_cinnamon_animations(False)
                    cur_pwr = get_power_profile()
                    if cur_pwr and cur_pwr != "performance":
                        state["prev_power_profile"] = cur_pwr
                        set_power_profile("performance")
                new_game_pids = [pid for pid in game_pids if pid not in self._boosted_once_pids]
                if new_game_pids:
                    boost_game_processes(new_game_pids, int(cfg.get("boost_nice", -10)))
                    self._boosted_once_pids.update(new_game_pids)
                    for pid in new_game_pids:
                        self._io_tier[pid] = "fg"
                self._boosted_once_pids &= game_pid_set
                save_state(state)
                if not was_game_notified(state):
                    state["notified_gb"] = True
                    save_state(state)
                    msg = f"{', '.join(state['games'])} | Protecting game RAM | Free RAM {pressure['avail_mb']} MiB"
                    print(f"[RAM++] GameBoost ON: {msg}", flush=True)
                    send_notice(cfg, "GameBoost Active", msg)
            else:
                if self._boosted_once_pids:
                    restore_game_processes(sorted(self._boosted_once_pids))
                    self._boosted_once_pids.clear()
                if state.get("gameboost_active"):
                    resumed = wake_pids(
                        {int(x["pid"]) for x in state.get("frozen", []) if x.get("reason") == "gameboost"},
                        state,
                    )
                    restarted = restore_paused_services(state)
                    prev_anim = state.get("prev_animations")
                    if prev_anim in ("true", "false") and shutil.which("gsettings"):
                        subprocess.run(
                            ["gsettings", "set", "org.cinnamon.desktop.interface", "enable-animations", prev_anim],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                    prev_pwr = state.pop("prev_power_profile", None)
                    if prev_pwr:
                        set_power_profile(str(prev_pwr))
                    state["gameboost_active"] = False
                    state["notified_gb"] = False
                    state["games"] = []
                    state["boosted_pids"] = []
                    save_state(state)
                    self._last_synced_profile = None
                    last_prewarm = 0.0
                    for lbl in grouped:
                        self._label_last_active[lbl] = wall_now
                    print(f"[RAM++] GameBoost YIELDED/OFF: Resumed {resumed} procs, restarted {restarted} services.", flush=True)
                    if not game_pids:
                        send_notice(cfg, "GameBoost Off", f"Restored {resumed} apps.")

                # Keep Sober config synced cleanly when no game is running
                if not game_pids:
                    eff = resolve_effective_profile(cfg)
                    if eff != self._last_synced_profile:
                        apply_sober_profile(eff)
                        self._last_synced_profile = eff

            # Learn real binary exe paths + apply transition-cached I/O QoS (no per-tick forks)
            for label, plist in grouped.items():
                if label == focused_label and plist:
                    self.habits.record_exe(label, plist[0]["pid"])
            alive_pids = set(procs_by_pid)
            for stale in list(self._io_tier):
                if stale not in alive_pids:
                    self._io_tier.pop(stale, None)

            # When the game is minimized, focused browser gets foreground priority; launching/closing apps stay boosted
            fg_pids = (
                (game_pid_set if focused_is_game else set())
                | {p["pid"] for p in grouped.get(focused_label, [])}
                | {p["pid"] for lbl in launching_labels for p in grouped.get(lbl, [])}
            )
            protected_or_closing = audio_labels | busy_labels | protected | closing_labels
            guard_pids = {
                p["pid"]
                for lbl in protected_or_closing
                for p in grouped.get(lbl, [])
            }
            bg_pids = (
                {int(x["pid"]) for x in state.get("frozen", [])}
                | (game_pid_set if (game_pid_set and not focused_is_game) else set())
                | {
                    p["pid"]
                    for lbl, plist in grouped.items()
                    if lbl != focused_label and lbl not in protected_or_closing and lbl not in launching_labels
                    for p in plist
                }
            )
            comp_boost_io = [pid for pid in compositor_pids if self._io_tier.get(pid) != "comp"]
            if comp_boost_io:
                set_io_class(comp_boost_io, background=False)
                for pid in comp_boost_io:
                    self._io_tier[pid] = "comp"
            fg_plus_closing = fg_pids | {p["pid"] for lbl in closing_labels for p in grouped.get(lbl, [])}
            fg_boost_io = [pid for pid in fg_plus_closing if self._io_tier.get(pid) != "fg" and pid not in compositor_pids]
            if fg_boost_io:
                set_io_class(fg_boost_io, background=False)
                for pid in fg_boost_io:
                    self._io_tier[pid] = "fg"
            bg_idle_io = [
                p["pid"]
                for lbl, plist in grouped.items()
                if lbl != focused_label and lbl not in protected_or_closing and lbl not in launching_labels
                and (wall_now - self._label_last_active.get(lbl, wall_now)) >= 10.0
                for p in plist
                if self._io_tier.get(p["pid"]) != "bg" and p["pid"] not in compositor_pids
            ]
            if not focused_is_game:
                bg_idle_io.extend(pid for pid in game_pid_set if self._io_tier.get(pid) != "bg")
            if bg_idle_io:
                set_io_class(bg_idle_io, background=True)
                for pid in bg_idle_io:
                    self._io_tier[pid] = "bg"
            if fg_pids or bg_pids or compositor_pids:
                smart_memory_purge(pressure["level"])
                focus_ram_and_reclaim(
                    fg_pids,
                    bg_pids,
                    pressure["level"],
                    guard_pids=guard_pids,
                    zram_used_pct=float(pressure.get("zram_used_pct", 0.0)),
                    game_active=bool(gb_active),
                    crash_prevent=bool(cfg.get("crash_prevent_enabled", True)),
                    io_psi_some10=float(pressure.get("psi_io_some10", 0.0)),
                    pause_reclaim=(now < self._reclaim_pause_until),
                    compositor_pids=compositor_pids,
                )

            crisis_streak, last_relief_ts, _ = auto_crash_prevent(
                cfg,
                pressure,
                grouped,
                focused_label,
                audio_labels,
                protected,
                cpu_pcts,
                state,
                crisis_streak,
                now,
                last_relief_ts,
            )

            publish_status_snapshot(pressure, state, game_names)
            if (now - last_clean) >= 900.0:
                self._self_clean(now, set(grouped))
                last_clean = now

            self.habits.maybe_save(now)
            self._focus_watcher.event.clear()
            self._focus_watcher.event.wait(timeout=eff_poll_sec)


def was_game_notified(state: Dict[str, Any]) -> bool:
    return bool(state.get("notified_gb"))


def compute_tray_dot_state(
    pressure: Dict[str, Any],
    state: Dict[str, Any],
    cfg: Dict[str, Any],
    wall_now: Optional[float] = None,
) -> Dict[str, Any]:
    """Maps live RAM pressure, overflow, crash-shield prevention, and launched games to tray dot color/blink."""
    now_ts = time.time() if wall_now is None else wall_now
    if not cfg.get("engine_enabled", True):
        return {"color": "off", "blink": False, "reason": "Engine Paused"}

    shields = state.get("crash_shields") or []
    if shields:
        last_epoch = float(shields[-1].get("epoch", 0.0))
        if (now_ts - last_epoch) <= 12.0:
            return {"color": "yellow", "blink": True, "reason": shields[-1].get("msg", "Crash Shield Active")}

    avail_pct = float(pressure.get("avail_pct", 100.0))
    psi_full = float(pressure.get("psi_mem_full10", 0.0))
    disk_swap = int(pressure.get("disk_swap_used_mb", 0))
    zram_pct = float(pressure.get("zram_used_pct", 0.0))
    if avail_pct < 10.0 or psi_full >= 10.0 or disk_swap >= 256 or zram_pct >= 92.0:
        return {"color": "red", "blink": True, "reason": f"RAM Overflowing ({avail_pct:.1f}% free)"}

    games = state.get("games") or state.get("games_running") or []
    if state.get("gameboost_active") or games:
        gtxt = ", ".join(games) if games else "Game Active"
        return {"color": "purple", "blink": False, "reason": f"GameBoost: {gtxt}"}

    level = pressure.get("level", "NORMAL")
    if level == "CRITICAL":
        return {"color": "red", "blink": False, "reason": f"Pressure Critical ({avail_pct:.1f}% free)"}
    if level == "ELEVATED":
        return {"color": "yellow", "blink": False, "reason": f"Pressure Moderate ({avail_pct:.1f}% free)"}
    return {"color": "green", "blink": False, "reason": f"Normal ({avail_pct:.1f}% free)"}
