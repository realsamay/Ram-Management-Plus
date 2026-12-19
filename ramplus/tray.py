"""Lightweight desktop panel dot applet with color + blink states for RAM MANAGEMENT++."""

from __future__ import annotations

import fcntl
import subprocess
import sys
from pathlib import Path
from typing import Dict, Optional

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from ramplus.engine import (
    RUNTIME_DIR,
    compute_pressure_snapshot,
    compute_tray_dot_state,
    load_config,
    load_state,
    read_status_snapshot,
    save_config,
    session_savings,
)

ICON_DIR = Path.home() / ".local" / "share" / "ram-management-plus" / "icons"
DOT_COLORS: Dict[str, str] = {
    "green": "#17CB00",
    "yellow": "#FF9F00",
    "red": "#FF1D1D",
    "purple": "#9333EA",
    "off": "#71717A",
    "dim": "#3F3F46",
}


def ensure_dot_icons() -> Dict[str, Path]:
    """Writes minimal crisp 24x24 SVG panel dot icons cleanly once and returns paths keyed by color."""
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, Path] = {}
    for name, color in DOT_COLORS.items():
        p = ICON_DIR / f"ramplus-dot-{name}.svg"
        op = "0.35" if name == "dim" else "0.95"
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
            f'<circle cx="12" cy="12" r="7" fill="{color}" fill-opacity="{op}" '
            f'stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="1.2"/>'
            f"</svg>\n"
        )
        if not p.exists() or p.read_text(encoding="utf-8", errors="ignore") != svg:
            p.write_text(svg, encoding="utf-8")
        paths[name] = p
    return paths


class TrayDotApplet:
    def __init__(self) -> None:
        self.icons = ensure_dot_icons()
        self._color = "green"
        self._blink = False
        self._blink_phase = True
        self._current_icon_key = ""
        self._visible = True
        self._backend: str = ""
        self._handle = None
        self._cli_path = str(Path(__file__).resolve().parent / "cli.py")

        self.menu = Gtk.Menu()
        self.item_status = Gtk.MenuItem(label="RAM MANAGEMENT++")
        self.item_status.set_sensitive(False)
        self.menu.append(self.item_status)
        self.menu.append(Gtk.SeparatorMenuItem())

        item_open = Gtk.MenuItem(label="Open Control Center")
        item_open.connect("activate", self._on_open_ui)
        self.menu.append(item_open)

        self.item_toggle = Gtk.MenuItem(label="Pause Optimizer")
        self.item_toggle.connect("activate", self._on_toggle_engine)
        self.menu.append(self.item_toggle)

        item_quit = Gtk.MenuItem(label="Quit Tray Dot")
        item_quit.connect("activate", lambda *_: Gtk.main_quit())
        self.menu.append(item_quit)
        self.menu.show_all()

        self._init_backend()
        self._refresh()
        GLib.timeout_add(2000, self._refresh)
        GLib.timeout_add(480, self._blink_tick)

    def _init_backend(self) -> None:
        init_icon = str(self.icons["green"])
        try:
            gi.require_version("XApp", "1.0")
            from gi.repository import XApp

            icon = XApp.StatusIcon()
            icon.set_name("ram-management-plus")
            icon.set_icon_name(init_icon)
            icon.set_tooltip_text("RAM MANAGEMENT++")
            icon.set_secondary_menu(self.menu)
            icon.connect("activate", self._on_open_ui)
            self._handle = icon
            self._backend = "xapp"
            return
        except Exception:
            pass

        try:
            gi.require_version("AyatanaAppIndicator3", "0.1")
            from gi.repository import AyatanaAppIndicator3 as AppInd

            ind = AppInd.Indicator.new(
                "ram-management-plus",
                "ramplus-dot-green",
                AppInd.IndicatorCategory.SYSTEM_SERVICES,
            )
            ind.set_icon_theme_path(str(ICON_DIR))
            ind.set_status(AppInd.IndicatorStatus.ACTIVE)
            ind.set_menu(self.menu)
            self._handle = ind
            self._backend = "ayatana"
            return
        except Exception:
            pass

        st_icon = Gtk.StatusIcon.new_from_file(init_icon)
        st_icon.set_tooltip_text("RAM MANAGEMENT++")
        st_icon.connect("activate", self._on_open_ui)
        st_icon.connect("popup-menu", lambda _i, btn, t: self.menu.popup(None, None, None, None, btn, t))
        self._handle = st_icon
        self._backend = "gtk"

    def _set_visible(self, visible: bool) -> None:
        if visible == self._visible:
            return
        self._visible = visible
        if self._backend in ("xapp", "gtk"):
            self._handle.set_visible(visible)
        elif self._backend == "ayatana":
            from gi.repository import AyatanaAppIndicator3 as AppInd

            self._handle.set_status(
                AppInd.IndicatorStatus.ACTIVE if visible else AppInd.IndicatorStatus.PASSIVE
            )

    def _apply_icon(self, key: str, tooltip: Optional[str] = None) -> None:
        if key != self._current_icon_key:
            self._current_icon_key = key
            path = str(self.icons.get(key, self.icons["green"]))
            if self._backend == "xapp":
                self._handle.set_icon_name(path)
            elif self._backend == "ayatana":
                self._handle.set_icon_full(f"ramplus-dot-{key}", "RAM MANAGEMENT++")
            else:
                self._handle.set_from_file(path)
        if tooltip is not None and self._backend in ("xapp", "gtk"):
            self._handle.set_tooltip_text(tooltip)

    def _refresh(self) -> bool:
        cfg = load_config()
        if not cfg.get("tray_enabled", True):
            self._blink = False
            self._blink_phase = True
            self._set_visible(False)
            return True
        self._set_visible(True)
        snap = read_status_snapshot(max_age=15.0)
        if snap is not None and isinstance(snap.get("pressure"), dict):
            p = snap["pressure"]
            st = {
                "gameboost_active": snap.get("gameboost_active", False),
                "games": snap.get("games") or [],
                "games_running": snap.get("games") or [],
                "crash_shields": snap.get("crash_shields") or [],
                "baseline": snap.get("baseline") or {},
            }
        else:
            st = load_state()
            p = compute_pressure_snapshot()
        sv = session_savings(p, st)
        dot = compute_tray_dot_state(p, st, cfg)
        self._color = dot["color"]
        self._blink = bool(dot["blink"])
        if not self._blink:
            self._blink_phase = True

        enabled = bool(cfg.get("engine_enabled", True))
        self.item_toggle.set_label("Pause Optimizer" if enabled else "Resume Optimizer")
        status_line = f"{dot['reason']}  •  Saved {sv['saved_pct']:.1f}% ({sv['saved_mb']} MiB)"
        self.item_status.set_label(status_line)
        tip = f"RAM MANAGEMENT++\n{dot['reason']}\nSaved: {sv['saved_pct']:.1f}% ({sv['saved_mb']} MiB) • RAM {p['avail_mb']}/{p['total_mb']} MiB free"
        self._apply_icon(self._color if self._blink_phase else "dim", tooltip=tip)
        return True

    def _blink_tick(self) -> bool:
        if not self._blink:
            return True
        self._blink_phase = not self._blink_phase
        self._apply_icon(self._color if self._blink_phase else "dim")
        return True

    def _on_open_ui(self, *_args) -> None:
        subprocess.Popen([sys.executable, self._cli_path, "ui"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _on_toggle_engine(self, *_args) -> None:
        cfg = load_config()
        cfg["engine_enabled"] = not bool(cfg.get("engine_enabled", True))
        save_config(cfg)
        self._refresh()


def launch_tray() -> int:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    lock_file = open(RUNTIME_DIR / "tray.lock", "w", encoding="utf-8")
    try:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0
    _applet = TrayDotApplet()
    Gtk.main()
    return 0
