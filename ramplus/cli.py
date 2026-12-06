#!/usr/bin/env python3
"""Unified CLI entrypoint for RAM MANAGEMENT++ & GameBoost."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running both installed and directly from repo symlink
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ramplus.benchmark import format_benchmark_report, run_full_benchmark
from ramplus.engine import (
    RamPlusDaemon,
    apply_sober_profile,
    collect_freeze_targets,
    compute_pressure_snapshot,
    deactivate_all,
    detect_running_games,
    freeze_records,
    habits_summary,
    is_on_ac_power,
    load_config,
    load_state,
    pause_background_services,
    resolve_effective_profile,
    save_config,
    save_state,
    scan_user_procs,
    session_savings,
    summarize_apps,
)
from ramplus.kernel import run_kernel_install_interactive


def cmd_status() -> int:
    cfg = load_config()
    st = load_state()
    p = compute_pressure_snapshot()
    procs = scan_user_procs()
    games, gpids = detect_running_games(procs, cfg)
    eff = resolve_effective_profile(cfg)
    apps = summarize_apps(cfg)

    sv = session_savings(p, st)
    print(f"RAM MANAGEMENT++ | Engine: {'ON' if cfg.get('engine_enabled', True) else 'OFF'} | Pressure: {p['level']}")
    print(f"RAM Saved: {sv['saved_pct']}% (~{sv['saved_mb']} MiB compressed; vs turn-on: {sv['avail_delta_mb']:+d} MiB free, {sv['extra_zram_mb']:+d} MiB zram)")
    print(f"Physical RAM: {p['used_mb']}/{p['total_mb']} MiB (Avail: {p['avail_mb']} MiB, {p['avail_pct']}%) | Effective Capacity: ~{p['effective_total_mb']} MiB ({p['effective_multiplier']}x)")
    print(f"zram ({p['zram_algo']}): {p['zram_orig_mb']} -> {p['zram_mem_mb']} MiB (ratio {p['zram_ratio']}x) | Disk swap: {p['disk_swap_used_mb']}/{p['disk_swap_total_mb']} MiB | swappiness={p['kernel']['swappiness']}")
    print(f"GameBoost: {'ACTIVE (' + ', '.join(games or ['Manual']) + ')' if st.get('gameboost_active') else 'Standby'} | Profile: {cfg.get('profile')} (effective: {eff}, AC: {is_on_ac_power()})")
    print(f"App Nap: {'ON' if cfg.get('app_nap_enabled', True) else 'OFF'} (idle={cfg.get('app_nap_idle_seconds')}s) | Frozen procs: {len(st.get('frozen', []))} | Paused services: {len(st.get('paused_services', []))}")
    shields = st.get("crash_shields", [])
    latest_sh = f" | Last: {shields[-1]['ts']} {shields[-1]['msg']}" if shields else ""
    print(f"Crash Shield: {'ON' if cfg.get('crash_prevent_enabled', True) else 'OFF'} (triggered={len(shields)}){latest_sh}")
    hb = habits_summary()
    if hb["top_apps"] or hb["adapted_timeouts"]:
        tops = ", ".join(f"{lbl}({cnt})" for lbl, cnt in hb["top_apps"][:3]) or "none"
        touts = ", ".join(f"{lbl}={int(s)}s" for lbl, s in list(hb["adapted_timeouts"].items())[:3]) or "default"
        print(f"Smart Habits: top=[{tops}] | timeouts=[{touts}]")
    if apps:
        print("Managed apps:")
        for a in apps[:8]:
            state_str = "FROZEN" if a["frozen"] else ("FOCUSED" if a["focused"] else "active")
            print(f"  - {a['label']}: {a['rss_kb']//1024} MiB RSS + {a['swap_kb']//1024} MiB Swap [{state_str}]")
    return 0


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "ui"

    if cmd == "ui":
        from ramplus.ui import launch_ui
        return launch_ui()
    if cmd == "tray":
        from ramplus.tray import launch_tray
        return launch_tray()
    if cmd == "daemon":
        RamPlusDaemon().run()
        return 0
    if cmd == "status":
        return cmd_status()
    if cmd == "on":
        cfg = load_config()
        st = load_state()
        st["manual_gameboost"] = True
        st["gameboost_active"] = True
        freeze_records(collect_freeze_targets(cfg), "manual_gameboost", st)
        pause_background_services(cfg, st)
        save_state(st)
        print(f"GameBoost enabled (frozen {len(st.get('frozen', []))} procs, paused {len(st.get('paused_services', []))} services).")
        return 0
    if cmd == "off":
        res = deactivate_all(load_config())
        print(f"Restored {res['resumed']} frozen processes and {res['restarted']} services.")
        return 0
    if cmd == "nap":
        cfg = load_config()
        st = load_state()
        n = freeze_records(collect_freeze_targets(cfg), "manual_nap", st)
        save_state(st)
        print(f"App Nap froze {n} background processes.")
        return 0
    if cmd == "wake":
        res = deactivate_all(load_config())
        print(f"Woke {res['resumed']} frozen processes and restored {res['restarted']} services.")
        return 0
    if cmd == "profile":
        if len(argv) < 3 or argv[2] not in ("auto", "balanced", "fps"):
            print("Usage: ram-management-plus profile <auto|balanced|fps>", file=sys.stderr)
            return 2
        cfg = load_config()
        cfg["profile"] = argv[2]
        save_config(cfg)
        eff = resolve_effective_profile(cfg)
        apply_sober_profile(eff)
        print(f"Profile set to '{argv[2]}' (effective: '{eff}').")
        return 0
    if cmd == "benchmark":
        print(format_benchmark_report(run_full_benchmark()))
        return 0
    if cmd == "install-kernel":
        res = run_kernel_install_interactive(use_pkexec=False)
        if res.stdout:
            print(res.stdout)
        if res.stderr:
            print(res.stderr, file=sys.stderr)
        return res.returncode

    print(
        "Usage: ram-management-plus <ui|tray|daemon|status|on|off|nap|wake|profile <auto|balanced|fps>|benchmark|install-kernel>",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
