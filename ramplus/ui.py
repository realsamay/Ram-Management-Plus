"""RAM MANAGEMENT++ UI: 1:1 Figma color-reactive aesthetic with ui-ux-pro-max spacing & sleek controls."""

from __future__ import annotations

import math
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from ramplus import APP_NAME, __version__
from ramplus.benchmark import format_benchmark_report, run_full_benchmark
from ramplus.engine import (
    apply_sober_profile,
    compute_pressure_snapshot,
    deactivate_all,
    detect_running_games,
    habits_summary,
    load_config,
    load_state,
    read_status_snapshot,
    resolve_effective_profile,
    save_config,
    save_state,
    scan_user_procs,
    session_savings,
    summarize_apps,
    wake_label,
)
from ramplus.kernel import run_kernel_install_interactive

PRESSURE_THEMES: Dict[str, Dict[str, Any]] = {
    "NORMAL": {
        "hex": "#17CB00",
        "rgb": (0.091, 0.797, 0.0),
        "glow": (0.114, 1.0, 0.0),
        "pill_text": "Pressure: Normal",
    },
    "ELEVATED": {
        "hex": "#FF9F00",
        "rgb": (1.0, 0.623, 0.0),
        "glow": (1.0, 0.623, 0.0),
        "pill_text": "Pressure: Moderate",
    },
    "CRITICAL": {
        "hex": "#FF1D1D",
        "rgb": (1.0, 0.112, 0.112),
        "glow": (1.0, 0.112, 0.112),
        "pill_text": "Pressure: Critical",
    },
}

CSS_DATA = b"""
window.ramplus-win {
    background-color: #FFFFFF;
    color: #09090B;
    font-family: Inter, Sans;
}
.tagline {
    font-family: Inter, Sans;
    font-size: 11px;
    font-weight: 700;
    color: #18181B;
}
.hero-pct {
    font-family: "Noto Sans Adlam Unjoined", Inter, Sans;
    font-size: 56px;
    font-weight: 800;
    color: #17CB00;
}
.hero-sub {
    font-family: Inter, Sans;
    font-size: 17px;
    font-weight: 600;
    color: #09090B;
}
.muted-sm {
    font-family: Inter, Sans;
    font-size: 11px;
    font-weight: 600;
    color: #52525B;
}
.row-title {
    font-family: Inter, Sans;
    font-size: 13px;
    font-weight: 600;
    color: #09090B;
}
.row-sub {
    font-family: Inter, Sans;
    font-size: 11px;
    color: #52525B;
}
.metric-title {
    font-family: Inter, Sans;
    font-size: 15px;
    font-weight: 600;
}
.metric-num {
    font-family: "Noto Sans Adlam Unjoined", Inter, Sans;
    font-size: 20px;
    font-weight: 700;
}
.pill-pressure {
    border-radius: 999px;
    padding: 5px 14px;
    font-size: 12px;
    font-weight: 700;
    color: #FFFFFF;
}
.pill-pressure-normal {
    background-color: #17CB00;
    box-shadow: 0 2px 16px rgba(23, 203, 0, 0.55);
}
.pill-pressure-elevated {
    background-color: #FF9F00;
    box-shadow: 0 2px 16px rgba(255, 159, 0, 0.58);
}
.pill-pressure-critical {
    background-color: #FF1D1D;
    box-shadow: 0 2px 16px rgba(255, 29, 29, 0.60);
}
button.btn-kernel {
    background-image: none;
    background-color: #473BFF;
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 600;
    border: none;
    border-radius: 999px;
    padding: 5px 14px;
    box-shadow: 0 2px 8px rgba(71, 59, 255, 0.35);
}
button.btn-kernel:hover {
    background-color: #5B50FF;
}
button.btn-sleek {
    background-image: none;
    background-color: #27272A;
    color: #FAFAFA;
    font-size: 11.5px;
    font-weight: 600;
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 999px;
    padding: 5px 12px;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.18);
}
button.btn-sleek:hover {
    background-color: #3F3F46;
}
button.btn-info-mini {
    background-image: none;
    background-color: rgba(24, 24, 27, 0.10);
    color: #18181B;
    font-size: 10.5px;
    font-weight: 700;
    border: 1px solid rgba(24, 24, 27, 0.22);
    border-radius: 999px;
    padding: 0px 6px;
    min-height: 18px;
    min-width: 18px;
}
button.btn-info-mini:hover {
    background-color: rgba(24, 24, 27, 0.20);
}
button.btn-about-top {
    background-image: none;
    background-color: #27272A;
    color: #FAFAFA;
    font-size: 11.5px;
    font-weight: 600;
    border: none;
    border-radius: 999px;
    padding: 5px 11px;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.16);
}
button.btn-about-top:hover {
    background-color: #3F3F46;
}
.profile-menu {
    background-image: none;
    background-color: rgba(59, 59, 59, 0.88);
    color: #FFFFFF;
    font-size: 11.5px;
    font-weight: 600;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 999px;
    padding: 5px 14px;
    box-shadow: 1px 3px 8px rgba(0, 0, 0, 0.24);
}
.profile-menu:hover {
    background-color: rgba(74, 74, 74, 0.94);
}
popover.profile-popover {
    background-color: #27272A;
    color: #FFFFFF;
    border-radius: 14px;
    border: 1px solid rgba(255, 255, 255, 0.14);
    padding: 6px;
}
button.profile-opt {
    background-image: none;
    background-color: transparent;
    color: #F4F4F5;
    font-size: 11.5px;
    font-weight: 600;
    border: none;
    border-radius: 8px;
    padding: 6px 10px;
}
button.profile-opt:hover {
    background-color: rgba(255, 255, 255, 0.12);
}
dialog.ramplus-modal {
    background-color: #FFFFFF;
    color: #09090B;
}
dialog.ramplus-modal button box {
    background-color: transparent;
}
.about-card {
    background-color: #F4F4F5;
    border: 1px solid #E4E4E7;
    border-radius: 16px;
    padding: 14px 16px;
}
.about-pill-ver {
    background-color: #DCFCE7;
    color: #166534;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}
.about-pill-sha {
    background-color: #E4E4E7;
    color: #3F3F46;
    border-radius: 999px;
    padding: 2px 9px;
    font-size: 10.5px;
    font-weight: 600;
    font-family: monospace;
}
.about-status-ok {
    background-color: #DCFCE7;
    color: #166534;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}
.about-status-err {
    background-color: #FEE2E2;
    color: #991B1B;
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}
button.about-btn-close {
    background-image: none;
    background-color: #E4E4E7;
    color: #18181B;
    font-size: 12px;
    font-weight: 600;
    border: none;
    border-radius: 999px;
    padding: 6px 20px;
}
button.about-btn-close:hover {
    background-color: #D4D4D8;
}
.badge-live {
    background-color: #DCFCE7;
    color: #166534;
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
.badge-qos {
    background-color: #E0F2FE;
    color: #075985;
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
.badge-muted {
    background-color: #E4E4E7;
    color: #3F3F46;
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
"""


_REPO_ROOT = Path(__file__).resolve().parent.parent
GITHUB_PROFILE_URL = "https://github.com/realsamay"
GITHUB_REPO_URL = "https://github.com/realsamay/Ram-Management-Plus"


def _sym_icon(name: str) -> Gtk.Image:
    return Gtk.Image.new_from_icon_name(name, Gtk.IconSize.MENU)


def check_git_update_status(repo_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Safely fetches origin branch, detects dirty trees/timeouts, and fast-forward pulls + reinstalls."""
    rdir = repo_dir or _REPO_ROOT
    if not (rdir / ".git").exists():
        return {
            "ok": False,
            "updated": False,
            "title": "Standalone install (no .git folder)",
            "detail": f"Cannot auto-pull updates in: {rdir}",
        }
    git_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        head = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=rdir, capture_output=True, text=True, timeout=10, env=git_env
        )
        cur_sha = head.stdout.strip() or "unknown"
        br_res = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=rdir, capture_output=True, text=True, timeout=10, env=git_env
        )
        branch = br_res.stdout.strip()
        if not branch or branch == "HEAD":
            branch = "main"

        fetch = subprocess.run(
            ["git", "fetch", "--quiet", "origin", branch],
            cwd=rdir,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=20,
            env=git_env,
        )
        if fetch.returncode != 0:
            err = (fetch.stderr or fetch.stdout).strip() or f"Could not reach origin/{branch}."
            return {"ok": False, "updated": False, "title": f"Update check failed ({cur_sha})", "detail": err}

        log_res = subprocess.run(
            ["git", "log", "--oneline", f"HEAD..origin/{branch}"],
            cwd=rdir,
            capture_output=True,
            text=True,
            timeout=10,
            env=git_env,
        )
        incoming = [ln.strip() for ln in log_res.stdout.splitlines() if ln.strip()]
        if not incoming:
            return {
                "ok": True,
                "updated": False,
                "title": f"Up to date — v{__version__} ({cur_sha})",
                "detail": f"You are already running the latest commit on origin/{branch}.",
            }

        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=rdir,
            capture_output=True,
            text=True,
            timeout=10,
            env=git_env,
        )
        if dirty.stdout.strip():
            files = ", ".join(ln[3:].strip() for ln in dirty.stdout.splitlines()[:4])
            return {
                "ok": False,
                "updated": False,
                "title": f"{len(incoming)} update(s) ready — local edits detected",
                "detail": f"Modified files blocked auto-pull: {files}\nCommit or stash them, then check again.",
            }

        pull = subprocess.run(
            ["git", "pull", "--ff-only", "origin", branch],
            cwd=rdir,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=25,
            env=git_env,
        )
        if pull.returncode != 0:
            err = (pull.stderr or pull.stdout).strip() or "Fast-forward pull failed."
            return {"ok": False, "updated": False, "title": f"{len(incoming)} update(s) ready, pull blocked", "detail": err}

        sub = subprocess.run(
            ["bash", "./install.sh"],
            cwd=rdir,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
        )
        new_sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=rdir, capture_output=True, text=True, timeout=10, env=git_env
        ).stdout.strip() or cur_sha
        commits_txt = "\n".join(f"• {c}" for c in incoming[:6])
        if sub.returncode != 0:
            err_tail = (sub.stderr or sub.stdout).strip()[-200:]
            return {
                "ok": False,
                "updated": True,
                "title": f"Pulled {cur_sha} → {new_sha} (install exit {sub.returncode})",
                "detail": f"{commits_txt}\n\n{err_tail}" if err_tail else commits_txt,
            }
        return {
            "ok": True,
            "updated": True,
            "title": f"Updated cleanly: {cur_sha} → {new_sha}",
            "detail": f"Installed latest commits:\n{commits_txt}\n\nClick 'Restart App' to load changes.",
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "updated": False,
            "title": "Update check timed out",
            "detail": "GitHub did not respond in time. Check your connection and retry.",
        }


def _rounded_rect(cr: Any, x: float, y: float, w: float, h: float, r: float) -> None:
    r = max(0.0, min(r, w / 2.0, h / 2.0))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2.0, 0.0)
    cr.arc(x + w - r, y + h - r, r, 0.0, math.pi / 2.0)
    cr.arc(x + r, y + h - r, r, math.pi / 2.0, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3.0 * math.pi / 2.0)
    cr.close_path()


def _cairo_linear(x0: float, y0: float, x1: float, y1: float) -> Any:
    import cairo
    return cairo.LinearGradient(x0, y0, x1, y1)


class FigmaPillSwitch(Gtk.DrawingArea):
    """Sleek 44x22 pill toggle keeping Figma #17CB00 (ON) / #DB0000 (OFF) indicator colors."""

    WIDTH = 44.0
    HEIGHT = 22.0

    def __init__(self, on_toggled: Callable[["FigmaPillSwitch", bool], None], tooltip: str = "") -> None:
        super().__init__()
        self._active = True
        self._on_toggled = on_toggled
        self.set_size_request(int(self.WIDTH), int(self.HEIGHT))
        self.set_valign(Gtk.Align.CENTER)
        if tooltip:
            self.set_tooltip_text(tooltip)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("draw", self._on_draw)
        self.connect("button-press-event", self._on_click)

    def get_active(self) -> bool:
        return self._active

    def set_active(self, val: bool) -> None:
        val = bool(val)
        if val != self._active:
            self._active = val
            self.queue_draw()

    def _on_click(self, _w: Gtk.Widget, _ev: Any) -> bool:
        self._active = not self._active
        self.queue_draw()
        self._on_toggled(self, self._active)
        return True

    def _on_draw(self, _w: Gtk.Widget, cr: Any) -> bool:
        w, h = self.WIDTH, self.HEIGHT
        r = h / 2.0
        # Soft elevation shadow
        cr.set_source_rgba(0, 0, 0, 0.14)
        _rounded_rect(cr, 0, 1.5, w, h - 0.5, r)
        cr.fill()

        # Track: #17CB00 ON / #DB0000 OFF
        if self._active:
            cr.set_source_rgb(0.091, 0.797, 0.0)
        else:
            cr.set_source_rgb(0.859, 0.0, 0.0)
        _rounded_rect(cr, 0, 0, w, h, r)
        cr.fill()

        # Inner shade
        cr.set_source_rgba(0, 0, 0, 0.10)
        cr.set_line_width(1.0)
        _rounded_rect(cr, 0.5, 0.5, w - 1.0, h - 1.0, r - 0.5)
        cr.stroke()

        # 18px white thumb
        tr = 9.0
        cx = (w - r) if self._active else r
        cr.set_source_rgba(0, 0, 0, 0.20)
        cr.arc(cx, r + 1.0, tr, 0, 2 * math.pi)
        cr.fill()

        cr.set_source_rgb(1.0, 1.0, 1.0)
        cr.arc(cx, r, tr, 0, 2 * math.pi)
        cr.fill()
        return False


class FigmaSegmentedBar(Gtk.DrawingArea):
    """1:1 FigCraft v2 pill progress bar: #D8D8D8 capsule recess, 56 segments, #BFDFB9 inactive ticks, top inner shadow."""

    SEGMENTS = 56
    INACTIVE_RGB = (0.749, 0.880, 0.728)  # #BFDFB9 from FigCraft Progress Bar v2
    GAP_RGB = (0.849, 0.849, 0.849)       # #D8D8D8 from FigCraft Group 110 backing

    def __init__(self) -> None:
        super().__init__()
        self._fraction = 0.0
        self._rgb: Tuple[float, float, float] = (0.091, 0.797, 0.0)
        self.set_size_request(340, 62)
        self.set_hexpand(True)
        self.connect("draw", self._on_draw)

    def update_state(self, fraction: float, rgb: Tuple[float, float, float]) -> None:
        f = max(0.0, min(1.0, float(fraction)))
        if abs(f - self._fraction) > 0.005 or rgb != self._rgb:
            self._fraction = f
            self._rgb = rgb
            self.queue_draw()

    def _on_draw(self, _w: Gtk.Widget, cr: Any) -> bool:
        alloc = self.get_allocation()
        w = max(140.0, float(alloc.width))
        h = max(48.0, float(alloc.height) - 9.0)
        rad = h / 2.0
        r, g, b = self._rgb

        # Ambient colored bottom-left glow matching FigCraft Progress Bar v2
        glow_grad = _cairo_linear(0.0, h / 2.0, w, h / 2.0)
        glow_grad.add_color_stop_rgba(0.0, r, g, b, 0.30)
        glow_grad.add_color_stop_rgba(0.55, r, g, b, 0.12)
        glow_grad.add_color_stop_rgba(1.0, 0.85, 0.85, 0.85, 0.02)
        cr.set_source(glow_grad)
        _rounded_rect(cr, 0.0, 4.5, w, h + 3.0, rad)
        cr.fill()

        # Crisp Figma dropShadow(offset=(0, 5), a=0.25) underneath pill
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.14)
        _rounded_rect(cr, 0.0, 4.0, w, h, rad)
        cr.fill()
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.16)
        _rounded_rect(cr, 0.0, 2.5, w, h, rad)
        cr.fill()

        # Clip cleanly inside 50px-style capsule
        cr.save()
        _rounded_rect(cr, 0.0, 0.0, w, h, rad)
        cr.clip()

        # #D8D8D8 gap backdrop
        cr.set_source_rgb(*self.GAP_RGB)
        cr.rectangle(0.0, 0.0, w, h)
        cr.fill()

        active_count = max(1, int(round(self._fraction * self.SEGMENTS))) if self._fraction > 0 else 0
        step = w / float(self.SEGMENTS)
        bar_w = max(2.2, step * 0.63)

        ir, ig, ib = self.INACTIVE_RGB
        for idx in range(self.SEGMENTS):
            bx = idx * step
            cr.set_source_rgb(r, g, b) if idx < active_count else cr.set_source_rgb(ir, ig, ib)
            cr.rectangle(bx, 0.0, bar_w, h)
            cr.fill()

        # Curved top innerShadow(offset=(0, 4), r=4, rgba(0,0,0,0.25)) matching FigCraft depth
        top_shade = _cairo_linear(0.0, 0.0, 0.0, 12.0)
        top_shade.add_color_stop_rgba(0.0, 0.0, 0.0, 0.0, 0.26)
        top_shade.add_color_stop_rgba(0.45, 0.0, 0.0, 0.0, 0.10)
        top_shade.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
        cr.set_source(top_shade)
        cr.rectangle(0.0, 0.0, w, 12.0)
        cr.fill()

        # Curved rim shadow following pill arcs at top & sides
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.20)
        cr.set_line_width(3.0)
        _rounded_rect(cr, 0.0, 1.5, w, h + 4.0, rad)
        cr.stroke()
        cr.restore()
        return False


class RamPlusWindow(Gtk.Window):
    def __init__(self) -> None:
        super().__init__(title=f"{APP_NAME} v{__version__}")
        self.set_default_size(1040, 540)
        self.set_size_request(900, 515)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.get_style_context().add_class("ramplus-win")

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS_DATA)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        self.cfg = load_config()
        self._syncing = False
        self._bench_running = False
        self._level = "NORMAL"
        self._win_focused = True
        self._win_iconified = False
        self._poll_ms = 2500

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        main_box.connect("draw", self._on_draw_backdrop)
        self._bg_box = main_box
        self.add(main_box)

        inner_pad = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        inner_pad.set_margin_top(14)
        inner_pad.set_margin_bottom(18)
        inner_pad.set_margin_start(24)
        inner_pad.set_margin_end(24)
        main_box.pack_start(inner_pad, True, True, 0)

        self._build_layout(inner_pad)

        GLib.idle_add(self._refresh_once)
        self._timer_id: Optional[int] = GLib.timeout_add(self._poll_ms, self._on_tick)
        self.connect("window-state-event", self._on_window_state)
        self.connect("focus-in-event", self._on_focus_change, True)
        self.connect("focus-out-event", self._on_focus_change, False)
        self.connect("destroy", self._on_destroy)

    def _build_layout(self, root: Gtk.Box) -> None:
        # 1. Unified Top Row: Left tagline + Right sleek Pressure pill, Kernel Tune button, Master toggle
        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        tag = Gtk.Label(
            label="RAM MANAGEMENT++  •  Automatic Linux Optimizer  •  Active in Background",
            xalign=0,
        )
        tag.get_style_context().add_class("tagline")
        tag.set_valign(Gtk.Align.CENTER)
        top_bar.pack_start(tag, True, True, 0)

        ctrl_right = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ctrl_right.set_valign(Gtk.Align.CENTER)

        self.lbl_pressure = Gtk.Label(label="Pressure: Normal")
        self.lbl_pressure.set_single_line_mode(True)
        self.lbl_pressure.get_style_context().add_class("pill-pressure")
        self.lbl_pressure.get_style_context().add_class("pill-pressure-normal")
        ctrl_right.pack_start(self.lbl_pressure, False, False, 0)

        self.btn_kernel = Gtk.Button(label="Apply Kernel Tune")
        self.btn_kernel.set_image(_sym_icon("emblem-system-symbolic"))
        self.btn_kernel.set_always_show_image(True)
        self.btn_kernel.get_style_context().add_class("btn-kernel")
        self.btn_kernel.connect("clicked", self._on_apply_kernel)
        ctrl_right.pack_start(self.btn_kernel, False, False, 0)

        btn_about = Gtk.Button(label="About")
        btn_about.set_image(_sym_icon("help-about-symbolic"))
        btn_about.set_always_show_image(True)
        btn_about.get_style_context().add_class("btn-about-top")
        btn_about.set_tooltip_text("App version, GitHub profile & Check for Updates")
        btn_about.connect("clicked", self._on_open_about_modal)
        ctrl_right.pack_start(btn_about, False, False, 0)

        self.sw_engine = FigmaPillSwitch(
            lambda _sw, val: self._set_cfg("engine_enabled", val),
            tooltip="Master Protection Switch (keeps running in background even if window closes)",
        )
        ctrl_right.pack_start(self.sw_engine, False, False, 2)
        top_bar.pack_end(ctrl_right, False, False, 0)
        root.pack_start(top_bar, False, False, 0)

        # 2. Hero Savings Anchor (aligned cleanly to left rail)
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        hero.set_margin_top(2)

        self.lbl_saved_pct = Gtk.Label(label="0.00%", xalign=0)
        self.lbl_saved_pct.get_style_context().add_class("hero-pct")
        hero.pack_start(self.lbl_saved_pct, False, False, 0)

        self.lbl_saved_title = Gtk.Label(xalign=0)
        self.lbl_saved_title.get_style_context().add_class("hero-sub")
        self.lbl_saved_title.set_markup(
            'RAM <span foreground="#17CB00"><b>Saved</b></span> Since Turn-On'
        )
        hero.pack_start(self.lbl_saved_title, False, False, 0)

        self.lbl_saved_sub = Gtk.Label(label="Measuring live compression and turn-on headroom...", xalign=0)
        self.lbl_saved_sub.get_style_context().add_class("muted-sm")
        hero.pack_start(self.lbl_saved_sub, False, False, 2)
        root.pack_start(hero, False, False, 0)

        # 3. Dual Memory Metric Columns (equal 50/50 split, 32px center gutter, flush left/right)
        metrics_grid = Gtk.Grid(column_spacing=32, row_spacing=2)
        metrics_grid.set_column_homogeneous(True)
        metrics_grid.set_margin_top(12)

        col1, self.lbl_ram_val, self.lbl_ram_sub, self.bar_ram = self._make_metric_col(
            '<span foreground="#52525B">Physical </span><span foreground="#09090B"><b>RAM</b></span><span foreground="#52525B"> Usage</span>'
        )
        col2, self.lbl_eff_val, self.lbl_eff_sub, self.bar_eff = self._make_metric_col(
            '<span foreground="#09090B"><b>Compressed</b></span><span foreground="#52525B"> Pool (Effective RAM)</span>'
        )
        metrics_grid.attach(col1, 0, 0, 1, 1)
        metrics_grid.attach(col2, 1, 0, 1, 1)
        root.pack_start(metrics_grid, False, False, 0)

        # 4. Frosted Translucent Glass Panel (flush with outer left/right rails, uniform 4/8px spacing)
        glass_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        glass_card.set_margin_top(12)
        glass_card.connect("draw", self._on_draw_glass_card)

        glass_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        glass_content.set_margin_top(14)
        glass_content.set_margin_bottom(14)
        glass_content.set_margin_start(20)
        glass_content.set_margin_end(20)
        glass_card.pack_start(glass_content, True, True, 0)

        self.sw_crash = self._add_glass_row(
            glass_content,
            "Auto Crash Prevention Shield",
            "Heals stalled processes & relieves background RAM pressure without killing browser tabs",
            "crash_prevent_enabled",
        )
        self.sw_app_nap = self._add_glass_row(
            glass_content,
            "Smart Background QoS",
            "Yields idle background CPU & I/O to focused apps safely without freezing windows",
            "app_nap_enabled",
        )
        self.sw_prewarm = self._add_glass_row(
            glass_content,
            "Predictive App Pre-Warming",
            "Learns switch habits and caches app binaries in Page Cache for faster launches",
            "prewarm_apps_enabled",
        )
        self.sw_autogb = self._add_glass_row(
            glass_content,
            "Audio-Safe Guard & Auto GameBoost",
            "Protects active audio streams and unlocks performance CPU/RAM during gaming",
            "auto_gameboost_enabled",
        )
        self.sw_tray = self._add_glass_row(
            glass_content,
            "Status Bar Indicator Dot",
            "Show or hide the live status dot in your system panel/tray",
            "tray_enabled",
            has_info=True,
        )

        # Sleek footer bar inside glass card
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        footer.set_margin_top(6)

        btn_apps = Gtk.Button(label="Apps & Crash Log")
        btn_apps.set_image(_sym_icon("view-list-symbolic"))
        btn_apps.set_always_show_image(True)
        btn_apps.get_style_context().add_class("btn-sleek")
        btn_apps.connect("clicked", self._on_open_apps_modal)
        footer.pack_start(btn_apps, False, False, 0)

        self.btn_bench = Gtk.Button(label="Benchmark (~3s)")
        self.btn_bench.set_image(_sym_icon("utilities-terminal-symbolic"))
        self.btn_bench.set_always_show_image(True)
        self.btn_bench.get_style_context().add_class("btn-sleek")
        self.btn_bench.connect("clicked", self._on_run_benchmark)
        footer.pack_start(self.btn_bench, False, False, 0)

        self.lbl_feedback = Gtk.Label(label="Standby", xalign=0)
        self.lbl_feedback.get_style_context().add_class("muted-sm")
        self.lbl_feedback.set_ellipsize(3)
        footer.pack_start(self.lbl_feedback, True, True, 6)

        self._profile_labels = {
            "balanced": "Balanced (Sharp Graphics, 60fps)",
            "auto": "Auto (AC / Battery)",
            "fps": "Max FPS (Quality 10, 45fps)",
        }
        self.btn_profile = Gtk.MenuButton()
        self.btn_profile.get_style_context().add_class("profile-menu")
        prof_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.lbl_profile_btn = Gtk.Label(label=self._profile_labels["balanced"])
        prof_box.pack_start(self.lbl_profile_btn, False, False, 0)
        prof_box.pack_start(_sym_icon("pan-down-symbolic"), False, False, 0)
        self.btn_profile.add(prof_box)

        self._profile_popover = Gtk.Popover()
        self._profile_popover.get_style_context().add_class("profile-popover")
        pop_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for val, text in self._profile_labels.items():
            opt = Gtk.Button(label=text)
            opt.set_alignment(0.0, 0.5)
            opt.get_style_context().add_class("profile-opt")
            opt.connect("clicked", self._on_profile_selected, val)
            pop_list.pack_start(opt, False, False, 0)
        pop_list.show_all()
        self._profile_popover.add(pop_list)
        self.btn_profile.set_popover(self._profile_popover)
        footer.pack_end(self.btn_profile, False, False, 0)

        glass_content.pack_start(footer, False, False, 0)
        root.pack_start(glass_card, False, False, 0)

    def _make_metric_col(self, title_markup: str) -> Tuple[Gtk.Box, Gtk.Label, Gtk.Label, FigmaSegmentedBar]:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        hdr = Gtk.Label(xalign=0)
        hdr.get_style_context().add_class("metric-title")
        hdr.set_markup(title_markup)
        box.pack_start(hdr, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        val = Gtk.Label(xalign=0)
        val.get_style_context().add_class("metric-num")
        sub = Gtk.Label(label="", xalign=1)
        sub.get_style_context().add_class("muted-sm")
        sub.set_single_line_mode(True)
        sub.set_valign(Gtk.Align.BASELINE)
        row.pack_start(val, False, False, 0)
        row.pack_end(sub, True, True, 0)
        box.pack_start(row, False, False, 2)

        bar = FigmaSegmentedBar()
        box.pack_start(bar, False, False, 2)
        return box, val, sub, bar

    def _add_glass_row(self, parent: Gtk.Box, title: str, subtitle: str, key: str, has_info: bool = False) -> FigmaPillSwitch:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        
        t_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        t = Gtk.Label(label=title, xalign=0)
        t.get_style_context().add_class("row-title")
        t_box.pack_start(t, False, False, 0)
        
        if has_info:
            info_btn = Gtk.Button(label="i")
            info_btn.get_style_context().add_class("btn-info-mini")
            info_btn.set_valign(Gtk.Align.CENTER)
            info_btn.set_tooltip_markup(
                "<b>Status Bar Dot Guide</b> <i>(click for full modal)</i>\n"
                "<span foreground='#17CB00'>●</span> <b>Green:</b> Normal RAM pressure (healthy)\n"
                "<span foreground='#FF9F00'>●</span> <b>Yellow:</b> Moderate / Elevated pressure\n"
                "<span foreground='#FF1D1D'>●</span> <b>Red:</b> Critical pressure\n"
                "<span foreground='#FF9F00'>◎</span> <b>Blinking Yellow:</b> Crash Shield prevented hang/crash\n"
                "<span foreground='#FF1D1D'>◎</span> <b>Blinking Red:</b> RAM overflowing (&lt;10% free / high swap)\n"
                "<span foreground='#9333EA'>●</span> <b>Purple:</b> Game launched (GameBoost active)"
            )
            info_btn.connect("clicked", self._on_show_tray_legend)
            t_box.pack_start(info_btn, False, False, 0)

        s = Gtk.Label(label=subtitle, xalign=0)
        s.get_style_context().add_class("row-sub")
        txt.pack_start(t_box, False, False, 0)
        txt.pack_start(s, False, False, 0)
        row.pack_start(txt, True, True, 0)

        sw = FigmaPillSwitch(lambda _w, val, k=key: self._set_cfg(k, val))
        row.pack_end(sw, False, False, 0)
        parent.pack_start(row, False, False, 0)
        return sw

    def _on_show_tray_legend(self, _btn: Gtk.Button) -> None:
        dlg = Gtk.Dialog(title="Status Dot Legend & States", transient_for=self, flags=Gtk.DialogFlags.MODAL)
        dlg.get_style_context().add_class("ramplus-modal")
        dlg.set_default_size(500, 340)
        dlg.add_button("Close", Gtk.ResponseType.CLOSE)
        
        content = dlg.get_content_area()
        content.set_margin_start(16)
        content.set_margin_end(16)
        content.set_margin_top(16)
        content.set_margin_bottom(16)
        
        lbl_title = Gtk.Label(xalign=0)
        lbl_title.set_markup("<b>RAM MANAGEMENT++ Status Dot Legend</b>")
        content.pack_start(lbl_title, False, False, 8)
        
        grid = Gtk.Grid()
        grid.set_column_spacing(16)
        grid.set_row_spacing(8)
        
        legend_data = [
            ("🟢 Green Dot", "Normal RAM pressure, optimal free memory and performance."),
            ("🟡 Yellow Dot", "Moderate / Elevated memory usage."),
            ("🔴 Red Dot", "Critical RAM pressure or high disk swap usage."),
            ("🟡 Blinking Yellow", "Crash Prevention Shield active (healing stalled processes)."),
            ("🔴 Blinking Red", "RAM Overflowing (<10% free / severe memory pressure)."),
            ("🟣 Purple Dot", "GameBoost active (game detected, priority optimized)."),
            ("⚫ Gray / Off", "Optimizer engine paused (turning Status Dot OFF hides it from the panel)."),
        ]
        
        for i, (col, desc) in enumerate(legend_data):
            c_lbl = Gtk.Label(label=col, xalign=0)
            c_lbl.get_style_context().add_class("row-title")
            d_lbl = Gtk.Label(label=desc, xalign=0)
            d_lbl.get_style_context().add_class("muted-sm")
            grid.attach(c_lbl, 0, i, 1, 1)
            grid.attach(d_lbl, 1, i, 1, 1)
            
        content.pack_start(grid, True, True, 8)
        dlg.show_all()
        dlg.run()
        dlg.destroy()

    def _on_draw_backdrop(self, w: Gtk.Widget, cr: Any) -> bool:
        alloc = w.get_allocation()
        width, height = float(alloc.width), float(alloc.height)
        theme = PRESSURE_THEMES.get(self._level, PRESSURE_THEMES["NORMAL"])
        gr, gg, gb = theme["glow"]

        cr.set_source_rgb(1.0, 1.0, 1.0)
        cr.rectangle(0, 0, width, height)
        cr.fill()

        # Upward Figma ambient glow gradient from bottom edge (no perimeter border per updated FigCraft)
        grad = _cairo_linear(0.0, height, 0.0, height * 0.28)
        grad.add_color_stop_rgba(0.0, gr, gg, gb, 0.80)
        grad.add_color_stop_rgba(0.50, gr, gg, gb, 0.24)
        grad.add_color_stop_rgba(1.0, 1.0, 1.0, 1.0, 0.0)
        cr.set_source(grad)
        cr.rectangle(0, height * 0.25, width, height * 0.75)
        cr.fill()
        return False

    def _on_draw_glass_card(self, w: Gtk.Widget, cr: Any) -> bool:
        alloc = w.get_allocation()
        width, height = float(alloc.width), float(alloc.height)
        rad = 24.0

        cr.set_source_rgba(0, 0, 0, 0.14)
        _rounded_rect(cr, 1.0, 3.5, width - 2.0, height - 3.5, rad)
        cr.fill()

        grad = _cairo_linear(0.0, 0.0, 0.0, height)
        grad.add_color_stop_rgba(0.0, 0.96, 0.96, 0.97, 0.76)
        grad.add_color_stop_rgba(1.0, 0.87, 0.87, 0.89, 0.60)
        cr.set_source(grad)
        _rounded_rect(cr, 0.0, 0.0, width, height - 3.0, rad)
        cr.fill()

        cr.set_source_rgba(1.0, 1.0, 1.0, 0.88)
        cr.set_line_width(1.2)
        _rounded_rect(cr, 0.6, 0.6, width - 1.2, height - 4.2, rad)
        cr.stroke()
        return False

    def _refresh_once(self) -> bool:
        self._refresh_ui()
        return False

    def _reschedule_timer(self, interval_ms: int) -> None:
        if interval_ms == self._poll_ms and self._timer_id is not None:
            return
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None
        self._poll_ms = interval_ms
        if interval_ms > 0:
            self._timer_id = GLib.timeout_add(interval_ms, self._on_tick)

    def _on_window_state(self, _w: Gtk.Widget, ev: Any) -> bool:
        iconified = bool(ev.new_window_state & Gdk.WindowState.ICONIFIED)
        if iconified != self._win_iconified:
            self._win_iconified = iconified
            if iconified:
                self._reschedule_timer(0)
            else:
                self._reschedule_timer(2500 if self._win_focused else 10000)
                GLib.idle_add(self._refresh_once)
        return False

    def _on_focus_change(self, _w: Gtk.Widget, _ev: Any, focused: bool) -> bool:
        self._win_focused = focused
        if not self._win_iconified:
            self._reschedule_timer(2500 if focused else 10000)
            if focused:
                GLib.idle_add(self._refresh_once)
        return False

    def _on_tick(self) -> bool:
        if not self._win_iconified:
            self._refresh_ui()
        return True

    def _on_destroy(self, *_args) -> None:
        if getattr(self, "_timer_id", None):
            GLib.source_remove(self._timer_id)
            self._timer_id = None

    def _refresh_ui(self) -> None:
        self.cfg = load_config()
        snap = read_status_snapshot(max_age=15.0)
        if snap is not None and isinstance(snap.get("pressure"), dict):
            p = snap["pressure"]
            games = list(snap.get("games") or [])
            st = {
                "gameboost_active": bool(snap.get("gameboost_active")),
                "games": games,
                "crash_shields": list(snap.get("crash_shields") or []),
                "prewarmed_apps": list(snap.get("prewarmed_apps") or []),
                "baseline": snap.get("baseline") or {},
            }
        else:
            st = load_state()
            p = compute_pressure_snapshot()
            games, _ = detect_running_games(scan_user_procs(), self.cfg)
        sv = session_savings(p, st)

        level = p["level"]
        theme = PRESSURE_THEMES.get(level, PRESSURE_THEMES["NORMAL"])
        if level != self._level:
            self._level = level
            self._bg_box.queue_draw()

        ctx = self.lbl_pressure.get_style_context()
        for cls in ("pill-pressure-normal", "pill-pressure-elevated", "pill-pressure-critical"):
            ctx.remove_class(cls)
        ctx.add_class(f"pill-pressure-{level.lower()}")
        self.lbl_pressure.set_text(theme["pill_text"])

        k = p["kernel"]
        if k["tuned"]:
            self.btn_kernel.set_label(f"Kernel Tuned ({p['zram_algo']}, sw={k['swappiness']})")
        elif k["has_zram"]:
            self.btn_kernel.set_label("Upgrade Kernel Tune")
        else:
            self.btn_kernel.set_label("Apply Kernel Tune")

        self._syncing = True
        self.sw_engine.set_active(bool(self.cfg.get("engine_enabled", True)))
        self.sw_crash.set_active(bool(self.cfg.get("crash_prevent_enabled", True)))
        self.sw_app_nap.set_active(bool(self.cfg.get("app_nap_enabled", True)))
        self.sw_prewarm.set_active(bool(self.cfg.get("prewarm_apps_enabled", True)))
        self.sw_autogb.set_active(bool(self.cfg.get("auto_gameboost_enabled", True)))
        self.sw_tray.set_active(bool(self.cfg.get("tray_enabled", True)))
        prof_key = str(self.cfg.get("profile", "balanced"))
        self.lbl_profile_btn.set_text(self._profile_labels.get(prof_key, self._profile_labels["balanced"]))
        self._syncing = False

        self.lbl_saved_pct.set_text(f"{sv['saved_pct']:.2f}%")
        self.lbl_saved_sub.set_text(
            f"~{sv['saved_mb']} MiB saved via lz4 compression  •  {sv['avail_delta_mb']:+d} MiB free since turn-on ({sv['extra_zram_mb']:+d} MiB zram)"
        )

        accent_hex = theme["hex"]
        self.lbl_ram_val.set_markup(
            f'<span foreground="{accent_hex}"><b>{p["used_mb"]}</b></span><span foreground="#09090B"><b> / {p["total_mb"]} MiB</b></span>'
        )
        self.lbl_ram_sub.set_text(
            f"Avail: {p['avail_mb']} MiB ({p['avail_pct']}%) • Disk swap: {p['disk_swap_used_mb']} MiB"
        )
        self.bar_ram.update_state(p["used_mb"] / max(1, p["total_mb"]), theme["rgb"])

        self.lbl_eff_val.set_markup(
            f'<span foreground="{accent_hex}"><b>~{p["effective_total_mb"]} MiB ({p["effective_multiplier"]}x)</b></span>'
        )
        self.lbl_eff_sub.set_text(f"{p['zram_algo']}: {p['zram_orig_mb']} → {p['zram_mem_mb']} MiB ({p['zram_ratio']}x)")
        self.bar_eff.update_state(min(1.0, p["zram_used_pct"] / 100.0 if p["zram_total_mb"] else 0.35), theme["rgb"])

        shields = st.get("crash_shields", [])
        prewarmed = ", ".join(st.get("prewarmed_apps", [])[:3]) or "Ready"
        gb_txt = f"GameBoost: {', '.join(games)}" if st.get("gameboost_active") else f"Shields: {len(shields)}"
        self.lbl_feedback.set_text(f"{gb_txt}  •  zram: {p['zram_used_pct']}%  •  Pre-warmed: {prewarmed}")

    def _set_cfg(self, key: str, state_val: bool) -> None:
        if self._syncing:
            return
        self.cfg[key] = bool(state_val)
        if key == "auto_gameboost_enabled":
            self.cfg["audio_safe_guard"] = True
        save_config(self.cfg)
        if key == "tray_enabled" and state_val:
            subprocess.Popen(
                [sys.executable, str(_REPO_ROOT / "ramplus" / "cli.py"), "tray"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if key == "engine_enabled":
            if not state_val:
                deactivate_all(self.cfg)
            else:
                snap = compute_pressure_snapshot()
                st = load_state()
                st["baseline"] = {
                    "avail_mb": snap["avail_mb"],
                    "used_mb": snap["used_mb"],
                    "zram_saved_mb": snap["zram_saved_mb"],
                }
                save_state(st)
        GLib.idle_add(self._refresh_once)

    def _on_profile_selected(self, _btn: Gtk.Button, val: str) -> None:
        self._profile_popover.popdown()
        if not self._syncing and val in ("auto", "balanced", "fps"):
            self.cfg["profile"] = val
            save_config(self.cfg)
            self.lbl_profile_btn.set_text(self._profile_labels.get(val, self._profile_labels["balanced"]))
            apply_sober_profile(resolve_effective_profile(self.cfg))

    def _on_apply_kernel(self, _btn: Gtk.Button) -> None:
        self.btn_kernel.set_sensitive(False)
        self.btn_kernel.set_label("Applying...")

        def worker() -> None:
            try:
                res = run_kernel_install_interactive(use_pkexec=True)
                rc = res.returncode
                out = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
            except Exception as exc:
                rc = 1
                out = str(exc)
            GLib.idle_add(self._on_kernel_done, rc, out)

        threading.Thread(target=worker, daemon=True).start()

    def _on_kernel_done(self, rc: int, output: str) -> bool:
        self.btn_kernel.set_sensitive(True)
        self._refresh_ui()
        dlg = Gtk.MessageDialog(
            transient_for=self,
            flags=0,
            message_type=Gtk.MessageType.INFO if rc == 0 else Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.OK,
            text="Kernel Tune Applied" if rc == 0 else "Kernel Tune Needs Root / Cancelled",
        )
        msg = output[-500:] if output else "Completed."
        if rc != 0:
            msg += "\n\nTip: On minimal distros without a polkit prompt, run:\nsudo ram-management-plus install-kernel"
        dlg.format_secondary_text(msg)
        dlg.run()
        dlg.destroy()
        return False

    def _on_open_apps_modal(self, _btn: Gtk.Button) -> None:
        dlg = Gtk.Dialog(title="Managed Apps & Crash Shield", transient_for=self, flags=Gtk.DialogFlags.MODAL)
        dlg.get_style_context().add_class("ramplus-modal")
        dlg.set_default_size(640, 460)
        dlg.add_button("Close", Gtk.ResponseType.CLOSE)

        area = dlg.get_content_area()
        area.set_spacing(10)
        area.set_margin_top(12)
        area.set_margin_bottom(12)
        area.set_margin_start(14)
        area.set_margin_end(14)

        hb = habits_summary()
        top_txt = ", ".join(f"{lbl} ({cnt})" for lbl, cnt in hb["top_apps"][:4]) or "Observing"
        st = load_state()
        shields = st.get("crash_shields", [])
        shield_txt = f"{shields[-1]['ts']} - {shields[-1]['msg']}" if shields else "No emergency triggers needed (system stable)"
        area.pack_start(Gtk.Label(label=f"Habit Learner: {top_txt}", xalign=0), False, False, 0)
        area.pack_start(Gtk.Label(label=f"Latest Crash Shield: {shield_txt}", xalign=0), False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_min_content_height(280)
        lb = Gtk.ListBox()
        lb.set_selection_mode(Gtk.SelectionMode.NONE)
        apps = summarize_apps(self.cfg)
        if not apps:
            row = Gtk.ListBoxRow()
            row.add(Gtk.Label(label="No heavy managed apps currently open.", margin=10))
            lb.add(row)
        for app in apps:
            row = Gtk.ListBoxRow()
            hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            hbox.set_margin_top(6)
            hbox.set_margin_bottom(6)
            hbox.set_margin_start(8)
            hbox.set_margin_end(8)
            hbox.pack_start(
                Gtk.Label(label=f"{app['label']}  •  {app['rss_kb']//1024} MiB RAM, {app['swap_kb']//1024} MiB Swap", xalign=0),
                True,
                True,
                0,
            )
            if app["protected"]:
                s_txt, b_cls = "Excluded", "badge-muted"
            elif app["focused"]:
                s_txt, b_cls = "Foreground", "badge-live"
            elif app["playing_audio"]:
                s_txt, b_cls = "Audio Safe", "badge-live"
            else:
                s_txt, b_cls = "Background QoS", "badge-qos"
            badge = Gtk.Label(label=s_txt)
            badge.get_style_context().add_class(b_cls)
            hbox.pack_start(badge, False, False, 4)

            sw_auto = Gtk.Switch()
            sw_auto.set_active(not app["protected"])
            sw_auto.connect("state-set", self._on_modal_toggle_app, app["label"])
            hbox.pack_end(sw_auto, False, False, 0)
            hbox.pack_end(Gtk.Label(label="Auto"), False, False, 4)
            row.add(hbox)
            lb.add(row)
        sw.add(lb)
        area.pack_start(sw, True, True, 0)
        dlg.show_all()
        dlg.run()
        dlg.destroy()

    def _on_modal_toggle_app(self, _sw: Gtk.Switch, enabled: bool, label: str) -> bool:
        prot = set(self.cfg.get("protected_labels", []))
        if enabled:
            prot.discard(label)
        else:
            prot.add(label)
            wake_label(label)
        self.cfg["protected_labels"] = sorted(prot)
        save_config(self.cfg)
        return False

    def _on_run_benchmark(self, _btn: Gtk.Button) -> None:
        if self._bench_running:
            return
        self._bench_running = True
        self.btn_bench.set_sensitive(False)
        self.btn_bench.set_label("Testing...")

        def worker() -> None:
            try:
                text = format_benchmark_report(run_full_benchmark())
            except Exception as exc:
                text = f"Benchmark failed: {exc}"
            GLib.idle_add(self._on_bench_done, text)

        threading.Thread(target=worker, daemon=True).start()

    def _on_open_about_modal(self, _btn: Gtk.Button) -> None:
        dlg = Gtk.Dialog(title=f"About {APP_NAME}", transient_for=self, flags=Gtk.DialogFlags.MODAL)
        dlg.get_style_context().add_class("ramplus-modal")
        dlg.set_default_size(500, 340)
        dlg.set_resizable(False)

        area = dlg.get_content_area()
        area.set_spacing(12)
        for edge in ("start", "end", "top", "bottom"):
            getattr(area, f"set_margin_{edge}")(18)

        cur_sha = ""
        if (_REPO_ROOT / ".git").exists():
            try:
                cur_sha = subprocess.check_output(
                    ["git", "rev-parse", "--short", "HEAD"],
                    cwd=_REPO_ROOT,
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                ).strip()
            except Exception:
                pass

        # Card 1: Clean identity, version pills & GitHub links
        id_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        id_card.get_style_context().add_class("about-card")

        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        dot = Gtk.DrawingArea()
        dot.set_size_request(14, 14)
        dot.set_valign(Gtk.Align.CENTER)

        def _draw_dot(_w: Gtk.Widget, cr: Any) -> bool:
            cr.set_source_rgb(0.091, 0.797, 0.0)
            cr.arc(7.0, 7.0, 6.0, 0, 2 * math.pi)
            cr.fill()
            return False

        dot.connect("draw", _draw_dot)
        title_row.pack_start(dot, False, False, 0)

        lbl_app = Gtk.Label(xalign=0)
        lbl_app.set_markup(f"<b>{APP_NAME}</b>")
        lbl_app.get_style_context().add_class("hero-sub")
        title_row.pack_start(lbl_app, False, False, 0)

        lbl_ver = Gtk.Label(label=f"v{__version__}")
        lbl_ver.get_style_context().add_class("about-pill-ver")
        lbl_ver.set_valign(Gtk.Align.CENTER)
        title_row.pack_start(lbl_ver, False, False, 0)

        if cur_sha:
            lbl_sha = Gtk.Label(label=cur_sha)
            lbl_sha.get_style_context().add_class("about-pill-sha")
            lbl_sha.set_valign(Gtk.Align.CENTER)
            title_row.pack_start(lbl_sha, False, False, 0)
        id_card.pack_start(title_row, False, False, 0)

        desc = Gtk.Label(
            label="Automatic Linux memory optimizer with LZ4 zram, focus-aware cgroup2 QoS, anti-hang shield & GameBoost.",
            xalign=0,
        )
        desc.set_line_wrap(True)
        desc.set_max_width_chars(52)
        desc.get_style_context().add_class("row-sub")
        id_card.pack_start(desc, False, False, 0)

        links_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_prof = Gtk.Button(label="GitHub Profile (@realsamay)")
        btn_prof.set_image(_sym_icon("emblem-web-symbolic"))
        btn_prof.set_always_show_image(True)
        btn_prof.get_style_context().add_class("btn-sleek")
        btn_prof.connect("clicked", lambda *_: webbrowser.open(GITHUB_PROFILE_URL))
        links_row.pack_start(btn_prof, False, False, 0)

        btn_repo = Gtk.Button(label="Project Repository")
        btn_repo.set_image(_sym_icon("folder-remote-symbolic"))
        btn_repo.set_always_show_image(True)
        btn_repo.get_style_context().add_class("btn-sleek")
        btn_repo.connect("clicked", lambda *_: webbrowser.open(GITHUB_REPO_URL))
        links_row.pack_start(btn_repo, False, False, 0)
        id_card.pack_start(links_row, False, False, 2)
        area.pack_start(id_card, False, False, 0)

        # Card 2: Software Updates with clear status pill, spinner & readable output
        upd_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        upd_card.get_style_context().add_class("about-card")

        upd_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        spinner = Gtk.Spinner()
        spinner.set_no_show_all(True)
        upd_hdr.pack_start(spinner, False, False, 0)

        lbl_upd_h = Gtk.Label(xalign=0)
        lbl_upd_h.set_markup("<b>Software Updates</b>")
        lbl_upd_h.get_style_context().add_class("row-title")
        upd_hdr.pack_start(lbl_upd_h, False, False, 0)

        upd_badge = Gtk.Label(label="Ready")
        upd_badge.get_style_context().add_class("badge-muted")
        upd_badge.set_valign(Gtk.Align.CENTER)
        upd_hdr.pack_start(upd_badge, False, False, 0)

        btn_chk = Gtk.Button(label="Check for Updates")
        btn_chk.set_image(_sym_icon("software-update-available-symbolic"))
        btn_chk.set_always_show_image(True)
        btn_chk.get_style_context().add_class("btn-kernel")
        upd_hdr.pack_end(btn_chk, False, False, 0)
        upd_card.pack_start(upd_hdr, False, False, 0)

        upd_detail = Gtk.Label(
            label="Checks origin/main on GitHub and reports exact commit status before pulling.",
            xalign=0,
        )
        upd_detail.set_line_wrap(True)
        upd_detail.set_max_width_chars(56)
        upd_detail.set_selectable(True)
        upd_detail.get_style_context().add_class("muted-sm")
        upd_card.pack_start(upd_detail, False, False, 0)
        area.pack_start(upd_card, True, True, 0)

        # Clean bottom button bar
        btm_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_restart = Gtk.Button(label="Restart App")
        btn_restart.get_style_context().add_class("btn-kernel")
        btn_restart.set_no_show_all(True)
        btm_row.pack_start(btn_restart, False, False, 0)

        btn_close = Gtk.Button(label="Close")
        btn_close.get_style_context().add_class("about-btn-close")
        btn_close.connect("clicked", lambda *_: dlg.response(Gtk.ResponseType.CLOSE))
        btm_row.pack_end(btn_close, False, False, 0)
        area.pack_start(btm_row, False, False, 2)

        def _set_badge(text: str, cls: str) -> None:
            ctx = upd_badge.get_style_context()
            for old in ("badge-muted", "about-status-ok", "about-status-err"):
                ctx.remove_class(old)
            ctx.add_class(cls)
            upd_badge.set_text(text)

        def _finish_check(res: Dict[str, Any]) -> bool:
            spinner.stop()
            spinner.hide()
            btn_chk.set_sensitive(True)
            btn_chk.set_label("Check Again")
            if res.get("updated") and res["ok"]:
                _set_badge("Updated", "about-status-ok")
                btn_restart.show()
            elif res["ok"]:
                _set_badge("Up to date", "about-status-ok")
            else:
                _set_badge("Needs attention", "about-status-err")
            upd_detail.set_markup(
                f"<b>{GLib.markup_escape_text(res['title'])}</b>\n{GLib.markup_escape_text(res['detail'])}"
            )
            return False

        def _run_check(_w: Gtk.Button) -> None:
            btn_chk.set_sensitive(False)
            btn_chk.set_label("Checking...")
            spinner.show()
            spinner.start()
            _set_badge("Checking", "badge-muted")
            upd_detail.set_text("Fetching origin branch from GitHub and verifying local checkout...")

            def worker() -> None:
                try:
                    res = check_git_update_status(_REPO_ROOT)
                except Exception as exc:
                    res = {"ok": False, "updated": False, "title": "Update check failed", "detail": str(exc)}
                GLib.idle_add(_finish_check, res)

            threading.Thread(target=worker, daemon=True).start()

        def _do_restart(_w: Gtk.Button) -> None:
            subprocess.Popen(
                [sys.executable, str(_REPO_ROOT / "ramplus" / "cli.py"), "ui"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            dlg.destroy()
            Gtk.main_quit()

        btn_chk.connect("clicked", _run_check)
        btn_restart.connect("clicked", _do_restart)
        dlg.show_all()
        dlg.run()
        dlg.destroy()

    def _on_bench_done(self, text: str) -> bool:
        self._bench_running = False
        self.btn_bench.set_sensitive(True)
        self.btn_bench.set_label("Benchmark (~3s)")
        dlg = Gtk.Dialog(title="RAM MANAGEMENT++ Speed Test", transient_for=self, flags=Gtk.DialogFlags.MODAL)
        dlg.get_style_context().add_class("ramplus-modal")
        dlg.set_default_size(640, 380)
        dlg.add_button("Close", Gtk.ResponseType.CLOSE)
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_monospace(True)
        tv.get_buffer().set_text(text)
        sw = Gtk.ScrolledWindow()
        sw.add(tv)
        dlg.get_content_area().pack_start(sw, True, True, 8)
        dlg.show_all()
        dlg.run()
        dlg.destroy()
        return False


def launch_ui() -> int:
    win = RamPlusWindow()
    win.connect("delete-event", Gtk.main_quit)
    win.show_all()
    Gtk.main()
    return 0
