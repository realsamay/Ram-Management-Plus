import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ramplus import benchmark, engine, kernel


class RamManagementPlusTests(unittest.TestCase):
    def test_collect_freeze_targets_respects_focus_audio_protected_and_games(self):
        cfg = json.loads(json.dumps(engine.DEFAULT_CONFIG))
        cfg["protected_labels"] = ["VS Code"]
        procs = [
            {"pid": 10, "ppid": 1, "comm": "sober", "cmdline": "/app/bin/sober", "cpu_ticks": 1, "starttime": 1, "state": "S", "rss_kb": 500000, "swap_kb": 0},
            {"pid": 11, "ppid": 1, "comm": "brave", "cmdline": "/opt/brave.com/brave/brave", "cpu_ticks": 1, "starttime": 2, "state": "S", "rss_kb": 400000, "swap_kb": 0},
            {"pid": 12, "ppid": 11, "comm": "brave", "cmdline": "/opt/brave.com/brave/brave --type=renderer", "cpu_ticks": 1, "starttime": 3, "state": "S", "rss_kb": 300000, "swap_kb": 0},
            {"pid": 13, "ppid": 1, "comm": "spotify", "cmdline": "/usr/share/spotify/spotify --disable-gpu", "cpu_ticks": 1, "starttime": 4, "state": "S", "rss_kb": 200000, "swap_kb": 0},
            {"pid": 14, "ppid": 1, "comm": "wordcraft", "cmdline": "/home/u/wordcraft-0.8.0.AppImage", "cpu_ticks": 1, "starttime": 5, "state": "S", "rss_kb": 130000, "swap_kb": 0},
            {"pid": 15, "ppid": 1, "comm": "code", "cmdline": "/usr/share/code/code", "cpu_ticks": 1, "starttime": 6, "state": "S", "rss_kb": 250000, "swap_kb": 0},
            {"pid": 16, "ppid": 1, "comm": "python", "cmdline": "/home/u/blink/blink/main.py daemon", "cpu_ticks": 1, "starttime": 7, "state": "S", "rss_kb": 80000, "swap_kb": 0},
        ]
        # Focus Brave (11), Spotify playing audio (13), VS Code protected (15) -> only WordCraft (14) is target
        targets = engine.collect_freeze_targets(
            cfg,
            procs=procs,
            focused_label="Brave",
            audio_pids={13},
            exclude_pids={10},
        )
        self.assertEqual([t["pid"] for t in targets], [14])

    def test_focus_wake_resumes_all_processes_of_focused_app_label(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            time.sleep(0.1)
            info = engine.get_proc_info(proc.pid)
            self.assertIsNotNone(info)
            with tempfile.TemporaryDirectory() as td:
                st_file = Path(td) / "state.json"
                with mock.patch.object(engine, "STATE_FILE", st_file), \
                     mock.patch.object(engine, "STATE_DIR", Path(td)), \
                     mock.patch("subprocess.run"):
                    st: dict = {"frozen": []}
                    rec = {**info, "label": "WordCraft"}
                    self.assertEqual(engine.freeze_records([rec], "app_nap", st), 1)
                    time.sleep(0.05)
                    self.assertEqual(engine.get_proc_info(proc.pid)["state"], "T")

                    woken = engine.wake_label("WordCraft", st)
                    self.assertEqual(woken, 1)
                    time.sleep(0.05)
                    self.assertIn(engine.get_proc_info(proc.pid)["state"], ("S", "R"))
                    self.assertEqual(st["frozen"], [])
        finally:
            proc.kill()
            proc.wait()

    def test_universal_kernel_script_generation_and_pressure_snapshot(self):
        script = kernel.generate_universal_kernel_script("tester")
        self.assertIn("ALGO=lz4", script)
        self.assertIn("zram-generator.conf", script)
        self.assertIn("tester - nice -10", script)
        self.assertIn("99-zz-ram-management-plus.conf", script)
        # Crash safety: must never restart zramswap while /dev/zram is already mounted
        self.assertIn("if ! grep -q '/dev/zram' /proc/swaps; then", script)
        chk = subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True)
        self.assertEqual(chk.returncode, 0, chk.stderr)
        snap = engine.compute_pressure_snapshot()
        self.assertIn(snap["level"], ("NORMAL", "ELEVATED", "CRITICAL"))
        self.assertGreater(snap["total_mb"], 0)
        self.assertGreaterEqual(snap["effective_multiplier"], 1.0)

    def test_app_nap_benchmark_measures_real_drop(self):
        res = benchmark.benchmark_app_nap_cpu_drop()
        self.assertGreaterEqual(res["cpu_reduction_pct"], 80.0)
        self.assertGreaterEqual(res["wakeup_reduction_pct"], 80.0)

    def test_prewarm_and_cgroup_focus_protection(self):
        hinted = engine.prewarm_app_binaries(max_total_mb=8)
        self.assertGreaterEqual(hinted, 0)
        # Reclaiming on empty PID sets should cleanly be a no-op returning 0
        self.assertEqual(engine.focus_ram_and_reclaim(set(), set(), "ELEVATED"), 0)

    def test_habit_tracker_learns_transitions_and_adapts_idle_timeout(self):
        with tempfile.TemporaryDirectory() as td:
            hfile = Path(td) / "habits.json"
            ht = engine.HabitTracker(hfile)
            for _ in range(3):
                ht.record_focus("Brave")
                ht.record_focus("Spotify")
            ordered = ht.ordered_prewarm_labels("Brave")
            self.assertEqual(ordered[0], "Spotify")

            new_idle = ht.record_wake("Brave", napped_seconds=8.0, base_idle=45.0)
            self.assertEqual(new_idle, 65.0)
            self.assertEqual(ht.effective_idle_seconds("Brave", 45.0, "NORMAL"), 65.0)
            self.assertEqual(ht.effective_idle_seconds("Brave", 45.0, "ELEVATED"), 25.0)
            self.assertEqual(ht.effective_idle_seconds("Brave", 45.0, "CRITICAL"), 10.0)
            ht.maybe_save(force=True)

            reloaded = engine.HabitTracker(hfile)
            self.assertEqual(reloaded.effective_idle_seconds("Brave", 45.0, "NORMAL"), 65.0)

    def test_select_nap_pids_never_sigstops_gui_or_browser_ipc(self):
        brave_procs = [
            {"pid": 100, "comm": "brave", "cmdline": "/app/brave/brave"},
            {"pid": 101, "comm": "brave", "cmdline": "/app/brave/brave --type=renderer"},
            {"pid": 102, "comm": "brave", "cmdline": "/app/brave/brave --type=utility --utility-sub-type=network.mojom.NetworkService"},
            {"pid": 103, "comm": "brave", "cmdline": "/app/brave/brave --type=renderer --extension-process"},
        ]
        self.assertEqual(engine.select_nap_pids(brave_procs), [])
        single_gui = [{"pid": 200, "comm": "Telegram", "cmdline": "/usr/bin/Telegram"}]
        self.assertEqual(engine.select_nap_pids(single_gui), [])

    def test_detect_running_games_ignores_shell_grep_and_reclaim_skips_full_zram(self):
        cfg = json.loads(json.dumps(engine.DEFAULT_CONFIG))
        procs = [
            {"pid": 300, "comm": "bash", "cmdline": "bash -c ls ~/.var/app/org.vinegarhq.Sober"},
            {"pid": 301, "comm": "grep", "cmdline": "grep org.vinegarhq.Sober log.txt"},
            {"pid": 302, "comm": "sober", "cmdline": "/app/bin/sober --game"},
        ]
        names, gpids = engine.detect_running_games(procs, cfg)
        self.assertEqual(names, ["Sober (Roblox)"])
        self.assertEqual(gpids, [302])

        with tempfile.TemporaryDirectory() as td:
            fg_cg = Path(td) / "fg"
            bg_cg = Path(td) / "bg"
            fg_cg.mkdir()
            bg_cg.mkdir()
            for fname in ("cpu.weight", "memory.low", "memory.reclaim"):
                (fg_cg / fname).write_text("0\n", encoding="utf-8")
                (bg_cg / fname).write_text("0\n", encoding="utf-8")
            (bg_cg / "memory.pressure").write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=0\n", encoding="utf-8")

            engine._RECLAIM_COOLDOWN_TS.clear()
            cg_map = {1: fg_cg, 2: bg_cg}
            with mock.patch.object(engine, "_proc_cgroup_dir", side_effect=lambda pid: cg_map.get(pid)):
                # Full zram (>= 80%): must apply QoS weights without writing memory.reclaim to disk swap
                r_full = engine.focus_ram_and_reclaim({1}, {2}, "CRITICAL", zram_used_pct=92.0, game_active=True)
                self.assertEqual(r_full, 0)
                self.assertEqual((fg_cg / "cpu.weight").read_text().strip(), "400")
                self.assertEqual((fg_cg / "memory.low").read_text().strip(), "402653184")
                self.assertEqual((bg_cg / "cpu.weight").read_text().strip(), "35")
                self.assertEqual((bg_cg / "memory.reclaim").read_text().strip(), "0")

                # Healthy zram (< 80%): gently reclaims 8M into zram
                # Patch: adjusted expectation for new pressure_level == "CRITICAL" logic
                r_ok = engine.focus_ram_and_reclaim({1}, {2}, "CRITICAL", zram_used_pct=55.0, game_active=False)
                self.assertEqual(r_ok, 1)
                self.assertEqual((bg_cg / "memory.reclaim").read_text().strip(), "8M")

    def test_flatpak_window_focus_resolves_via_wm_class_and_not_responding_title(self):
        cfg = json.loads(json.dumps(engine.DEFAULT_CONFIG))
        brave_win = {"wid": "0x4800004", "pid": 2, "wm_class": "brave-browser brave-browser", "wm_name": "spotify - web player - brave", "gtk_app_id": ""}
        self.assertEqual(engine.match_window_label(brave_win, cfg, {}), "Brave")
        stalled_win = {"wid": "0x999", "pid": 999999, "wm_class": "muffin dialog", "wm_name": "brave web browser is not responding", "gtk_app_id": ""}
        self.assertEqual(engine.match_window_label(stalled_win, cfg, {}), "Brave")

    def test_launcher_wake_resumes_frozen_app_on_new_pid(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            time.sleep(0.1)
            info = engine.get_proc_info(proc.pid)
            self.assertIsNotNone(info)
            with tempfile.TemporaryDirectory() as td:
                st_file = Path(td) / "state.json"
                h_file = Path(td) / "habits.json"
                with mock.patch.object(engine, "STATE_FILE", st_file), \
                     mock.patch.object(engine, "STATE_DIR", Path(td)), \
                     mock.patch.object(engine, "HABITS_FILE", h_file), \
                     mock.patch("subprocess.run"):
                    cfg = json.loads(json.dumps(engine.DEFAULT_CONFIG))
                    daemon = engine.RamPlusDaemon()
                    st: dict = {"frozen": []}
                    engine.freeze_records([{**info, "label": "Brave"}], "app_nap", st)
                    time.sleep(0.05)
                    self.assertEqual(engine.get_proc_info(proc.pid)["state"], "T")

                    fake_new = {proc.pid + 90000: {"pid": proc.pid + 90000, "comm": "brave", "cmdline": "/opt/brave.com/brave/brave https://example.com"}}
                    daemon._wake_new_launchers({proc.pid + 90000}, fake_new, st, cfg)
                    time.sleep(0.05)
                    self.assertIn(engine.get_proc_info(proc.pid)["state"], ("S", "R"))
                    self.assertEqual(st["frozen"], [])
        finally:
            proc.kill()
            proc.wait()

    def test_session_savings_calculation_and_delegation_script(self):
        script = kernel.generate_universal_kernel_script("tester")
        self.assertIn("Delegate=cpu cpuset io memory pids", script)
        self.assertIn("LimitNICE=-10", script)
        self.assertIn("LimitNOFILE=65536", script)
        self.assertIn("vm.max_map_count = 1048576", script)
        self.assertIn("PERCENT=75", script)

        pressure = {"avail_mb": 4200, "zram_saved_mb": 2000, "ram_saved_pct": 33.3}
        st = {"baseline": {"avail_mb": 3500, "zram_saved_mb": 1600}}
        sv = engine.session_savings(pressure, st)
        self.assertEqual(sv["saved_pct"], 33.3)
        self.assertEqual(sv["saved_mb"], 2000)
        self.assertEqual(sv["avail_delta_mb"], 700)
        self.assertEqual(sv["extra_zram_mb"], 400)

        with tempfile.TemporaryDirectory() as td:
            ht = engine.HabitTracker(Path(td) / "habits.json")
            ht.record_exe("Python", os.getpid())
            self.assertIn("Python", ht.data["exe_paths"])

    def test_auto_crash_prevent_never_kills_tabs_and_heals_stalled_procs(self):
        cfg = json.loads(json.dumps(engine.DEFAULT_CONFIG))
        grouped = {
            "Brave": [
                {"pid": 500, "comm": "brave", "cmdline": "/app/brave/brave", "rss_kb": 600000, "state": "S"},
                {"pid": 501, "comm": "brave", "cmdline": "/app/brave/brave --type=renderer", "rss_kb": 520000, "state": "T"},
                {"pid": 502, "comm": "brave", "cmdline": "/app/brave/brave --type=renderer", "rss_kb": 700000, "state": "S"},
            ],
        }
        crisis = {"avail_pct": 7.5, "psi_mem_full10": 16.0, "zram_used_pct": 55.0}
        with tempfile.TemporaryDirectory() as td:
            st_file = Path(td) / "state.json"
            with mock.patch.object(engine, "STATE_FILE", st_file), \
                 mock.patch.object(engine, "STATE_DIR", Path(td)), \
                 mock.patch.object(engine, "focus_ram_and_reclaim", return_value=2) as mreclaim, \
                 mock.patch("os.kill") as mkill:
                st: dict = {"frozen": []}
                s1, ts1, msg1 = engine.auto_crash_prevent(
                    cfg, crisis, grouped, "WordCraft", set(), set(), {}, st, 0, 100.0, 0.0
                )
                self.assertEqual(s1, 0)
                self.assertIsNotNone(msg1)
                # Never sends SIGTERM/SIGKILL to browser tabs; only heals stalled T-state proc 501 with SIGCONT
                mkill.assert_called_once_with(501, engine.signal.SIGCONT)
                mreclaim.assert_called_once()
                self.assertEqual(len(st["crash_shields"]), 1)

    def test_no_idle_io_starvation_game_focus_and_zram_ceiling(self):
        cfg = json.loads(json.dumps(engine.DEFAULT_CONFIG))
        self.assertEqual(engine._ioprio_value(True), (2 << 13) | 6)
        self.assertEqual(engine._ioprio_value(False), (2 << 13) | 1)
        self.assertEqual(engine._ioprio_value(None), (2 << 13) | 4)

        # Direct syscall path makes zero subprocess forks; fallback uses ionice BE-6 (never Idle class 3)
        with mock.patch("subprocess.run") as mrun:
            engine.set_io_class([os.getpid()], background=False)
            mrun.assert_not_called()
        with mock.patch.object(engine, "_LIBC", None), \
             mock.patch("shutil.which", return_value="/usr/bin/ionice"), \
             mock.patch("subprocess.run") as mrun:
            engine.set_io_class([4242], background=True)
            cmd = mrun.call_args[0][0]
            self.assertEqual(cmd[:5], ["ionice", "-c", "2", "-n", "6"])
            self.assertNotIn("3", cmd)

        # Focused game matches WM_CLASS, while a Brave tab titled "Roblox" must NOT falsely hold GameBoost
        self.assertTrue(
            engine.is_game_window_focused({"pid": 999, "wm_class": "sober org.vinegarhq.sober", "wm_name": "Sober"}, {111}, cfg)
        )
        self.assertFalse(
            engine.is_game_window_focused({"pid": 222, "wm_class": "brave-browser Brave-browser", "wm_name": "Roblox - Brave"}, {111}, cfg)
        )

        # Verify zram_used_pct >= 74% refuses memory.reclaim so background tabs are never pushed to slow disk swap
        with tempfile.TemporaryDirectory() as td:
            cg_fg = Path(td) / "fg"
            cg_bg = Path(td) / "bg"
            cg_fg.mkdir()
            cg_bg.mkdir()
            for cg in (cg_fg, cg_bg):
                (cg / "cpu.weight").write_text("100")
                (cg / "memory.low").write_text("0")
                (cg / "memory.reclaim").write_text("0")
                (cg / "memory.pressure").write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")
            with mock.patch.object(engine, "_proc_cgroup_dir", side_effect=lambda pid: cg_fg if pid == 1 else cg_bg):
                reclaimed = engine.focus_ram_and_reclaim({1}, {2}, "CRITICAL", zram_used_pct=78.0, game_active=False)
                self.assertEqual(reclaimed, 0)
                self.assertEqual((cg_bg / "cpu.weight").read_text(), "35")
                self.assertEqual((cg_fg / "memory.low").read_text(), "268435456")

    def test_cross_distro_kernel_zram_fallback_and_non_cinnamon_guard(self):
        script = kernel.generate_universal_kernel_script("tester")
        self.assertIn("ramplus-zram.service", script)
        self.assertIn("/usr/local/bin/ramplus-zram-setup", script)
        self.assertIn("vm.vfs_cache_pressure = 50", script)
        self.assertIn("vm.dirty_bytes = 268435456", script)
        self.assertIn("60-ramplus-io-scheduler.rules", script)
        self.assertIn("99-ramplus-mglru.conf", script)
        self.assertIn("/sys/kernel/mm/lru_gen/min_ttl_ms", script)
        chk = subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True)
        self.assertEqual(chk.returncode, 0, chk.stderr)

        with mock.patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "LXQt"}):
            with mock.patch("subprocess.check_output") as msub:
                self.assertIsNone(engine.set_cinnamon_animations(False))
                msub.assert_not_called()

    def test_tray_dot_states_and_icons_and_cache(self):
        from ramplus import tray

        cfg = json.loads(json.dumps(engine.DEFAULT_CONFIG))
        self.assertEqual(
            engine.compute_tray_dot_state({"level": "NORMAL", "avail_pct": 45.0}, {}, cfg)["color"],
            "green",
        )
        self.assertEqual(
            engine.compute_tray_dot_state({"level": "ELEVATED", "avail_pct": 20.0}, {}, cfg)["color"],
            "yellow",
        )
        self.assertEqual(
            engine.compute_tray_dot_state({"level": "CRITICAL", "avail_pct": 11.2}, {}, cfg),
            {"color": "red", "blink": False, "reason": "Pressure Critical (11.2% free)"},
        )
        self.assertEqual(
            engine.compute_tray_dot_state({"level": "CRITICAL", "avail_pct": 8.5}, {}, cfg)["blink"],
            True,
        )
        self.assertEqual(
            engine.compute_tray_dot_state({"level": "ELEVATED", "avail_pct": 22.0}, {"gameboost_active": True, "games": ["Sober"]}, cfg),
            {"color": "purple", "blink": False, "reason": "GameBoost: Sober"},
        )
        shield_state = engine.compute_tray_dot_state(
            {"level": "CRITICAL", "avail_pct": 6.0},
            {"crash_shields": [{"epoch": 1000.0, "msg": "Shielded"}]},
            cfg,
            wall_now=1005.0,
        )
        self.assertEqual((shield_state["color"], shield_state["blink"]), ("yellow", True))

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            with mock.patch.object(tray, "ICON_DIR", td_path):
                icons = tray.ensure_dot_icons()
            self.assertTrue(all(icons[k].is_file() for k in ("green", "yellow", "red", "purple", "dim", "off")))

            cfg_file = td_path / "cfg.json"
            st_file = td_path / "st.json"
            engine._CFG_CACHE.clear()
            engine._STATE_CACHE.clear()
            with mock.patch.object(engine, "CONFIG_FILE", cfg_file), \
                 mock.patch.object(engine, "CONFIG_DIR", td_path), \
                 mock.patch.object(engine, "STATE_FILE", st_file), \
                 mock.patch.object(engine, "STATE_DIR", td_path):
                c1 = engine.load_config()
                c1["poll_interval_seconds"] = 3.0
                engine.save_config(c1)
                self.assertEqual(engine.load_config()["poll_interval_seconds"], 3.0)
                engine.save_state({"games_running": ["TestGame"]})
                self.assertEqual(engine.load_state()["games_running"], ["TestGame"])

    def test_tray_hides_when_disabled_and_about_update_status(self):
        from ramplus import tray, ui

        fake_handle = mock.Mock()
        dummy = tray.TrayDotApplet.__new__(tray.TrayDotApplet)
        dummy.icons = {"green": Path("g.svg"), "dim": Path("d.svg")}
        dummy._color = "green"
        dummy._blink = True
        dummy._blink_phase = False
        dummy._current_icon_key = ""
        dummy._visible = True
        dummy._backend = "xapp"
        dummy._handle = fake_handle
        dummy.item_toggle = mock.Mock()
        dummy.item_status = mock.Mock()

        with mock.patch.object(tray, "load_config", return_value={"tray_enabled": False, "engine_enabled": True}):
            dummy._refresh()
        fake_handle.set_visible.assert_called_once_with(False)
        self.assertFalse(dummy._blink)

        with mock.patch.object(tray, "load_config", return_value={"tray_enabled": True, "engine_enabled": True}), \
             mock.patch.object(tray, "load_state", return_value={}), \
             mock.patch.object(tray, "compute_pressure_snapshot", return_value={"level": "NORMAL", "avail_pct": 50.0, "avail_mb": 4000, "total_mb": 8000}), \
             mock.patch.object(tray, "session_savings", return_value={"saved_pct": 10.0, "saved_mb": 500}):
            dummy._refresh()
        fake_handle.set_visible.assert_called_with(True)

        with tempfile.TemporaryDirectory() as td:
            non_git = Path(td)
            res = ui.check_git_update_status(non_git)
            self.assertFalse(res["ok"])
            self.assertFalse(res["updated"])
            self.assertIn("Standalone", res["title"])

            (non_git / ".git").mkdir()
            cp_sha = subprocess.CompletedProcess([], 0, stdout="abc1234\n", stderr="")
            cp_br = subprocess.CompletedProcess([], 0, stdout="main\n", stderr="")
            cp_fetch = subprocess.CompletedProcess([], 0, stdout="", stderr="")
            cp_log = subprocess.CompletedProcess([], 0, stdout="", stderr="")
            with mock.patch("subprocess.run", side_effect=[cp_sha, cp_br, cp_fetch, cp_log]):
                up = ui.check_git_update_status(non_git)
            self.assertTrue(up["ok"])
            self.assertFalse(up["updated"])
            self.assertIn("Up to date", up["title"])

            cp_log_new = subprocess.CompletedProcess([], 0, stdout="deadbeef fix: speed\n", stderr="")
            cp_dirty = subprocess.CompletedProcess([], 0, stdout=" M ramplus/ui.py\n", stderr="")
            with mock.patch("subprocess.run", side_effect=[cp_sha, cp_br, cp_fetch, cp_log_new, cp_dirty]):
                blocked = ui.check_git_update_status(non_git)
            self.assertFalse(blocked["ok"])
            self.assertIn("local edits", blocked["title"])

    def test_v140_snapshot_bus_cache_guards_and_hwp(self):
        script = kernel.generate_universal_kernel_script("tester")
        self.assertIn("99-ramplus-hwp.conf", script)
        self.assertIn("hwp_dynamic_boost", script)
        self.assertIn("min_ttl_ms", script)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            snap_file = td_path / "status.json"
            with mock.patch.object(engine, "STATUS_FILE", snap_file):
                engine.publish_status_snapshot({"level": "NORMAL", "avail_pct": 42.0}, {"gameboost_active": False}, [])
                got = engine.read_status_snapshot(max_age=10.0)
                self.assertIsNotNone(got)
                self.assertEqual(got["pressure"]["avail_pct"], 42.0)

            # Root-only smart_memory_purge must be a no-op when unprivileged
            with mock.patch("os.geteuid", return_value=1000), mock.patch("builtins.open") as mopen:
                engine.smart_memory_purge("CRITICAL")
                mopen.assert_not_called()

            # ALSA silent fast path must skip pactl completely
            with mock.patch.object(engine, "_has_running_alsa_pcm", return_value=False), \
                 mock.patch("subprocess.check_output") as msub:
                self.assertEqual(engine.get_audio_active_pids(), set())
                msub.assert_not_called()

            # Transition-cached cgroup write skips duplicate sysfs writes
            cg = td_path / "cg"
            cg.mkdir()
            (cg / "io.weight").write_text("100")
            engine._CG_WRITE_CACHE.clear()
            engine._write_cg_cached(cg, "io.weight", "500")
            self.assertEqual((cg / "io.weight").read_text(), "500")
            (cg / "io.weight").write_text("sentinel")
            engine._write_cg_cached(cg, "io.weight", "500")
            self.assertEqual((cg / "io.weight").read_text(), "sentinel")

            # Also verify save_state dirty check skips redundant write when identical
            st_file = td_path / "state.json"
            engine._STATE_CACHE.clear()
            with mock.patch.object(engine, "STATE_FILE", st_file):
                engine.save_state({"a": 1})
                ino1 = st_file.stat().st_ino
                engine.save_state({"a": 1})
                self.assertEqual(st_file.stat().st_ino, ino1)

    def test_closing_stutter_guards_compositor_io_psi_and_appimage_discovery(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            apps_dir = td_path / "Applications"
            apps_dir.mkdir()
            for name in ("AppA-1.0.AppImage", "AppB-2.0.AppImage", "AppC-3.0.AppImage", "figcraft-0.7.0.AppImage", "helium-0.21.AppImage"):
                (apps_dir / name).write_bytes(b"\x7fELF")

            cfg = json.loads(json.dumps(engine.DEFAULT_CONFIG))
            with mock.patch.object(engine, "HOME", td_path):
                discovered = engine.discover_app_asset_paths(
                    extra_paths={"FigCraft": "/tmp/.mount_fig123/usr/bin/figcraft"},
                    cfg=cfg,
                )
            self.assertIn("FigCraft", discovered)
            self.assertEqual(discovered["FigCraft"][0].name, "figcraft-0.7.0.AppImage")
            self.assertIn("Helium", discovered)
            self.assertIn("AppA", discovered)

            cg_fg = td_path / "fg"
            cg_comp = td_path / "comp"
            cg_bg = td_path / "bg"
            for cg in (cg_fg, cg_comp, cg_bg):
                cg.mkdir()
                (cg / "cpu.weight").write_text("100")
                (cg / "memory.low").write_text("0")
                (cg / "memory.reclaim").write_text("0")
                (cg / "memory.pressure").write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")

            engine._RECLAIM_COOLDOWN_TS.clear()
            cg_map = {1: cg_fg, 2: cg_comp, 3: cg_bg}
            with mock.patch.object(engine, "_proc_cgroup_dir", side_effect=lambda pid: cg_map.get(pid)):
                # High io PSI or active app-close pause must skip memory.reclaim while still shielding compositor
                self.assertEqual(
                    engine.focus_ram_and_reclaim({1}, {3}, "CRITICAL", zram_used_pct=40.0, io_psi_some10=22.0, compositor_pids={2}),
                    0,
                )
                self.assertEqual(
                    engine.focus_ram_and_reclaim({1}, {3}, "CRITICAL", zram_used_pct=40.0, pause_reclaim=True, compositor_pids={2}),
                    0,
                )
                self.assertEqual((cg_comp / "cpu.weight").read_text(), "450")
                self.assertEqual((cg_comp / "memory.low").read_text(), "134217728")
                self.assertEqual((cg_bg / "memory.reclaim").read_text(), "0")


if __name__ == "__main__":
    unittest.main(verbosity=2)
