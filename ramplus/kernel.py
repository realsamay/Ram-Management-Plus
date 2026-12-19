"""Cross-distro Linux kernel memory, zram, sysctl, RAPL power, and priority tuning."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional


def read_sysctl(key: str, default: str = "") -> str:
    p = Path("/proc/sys") / key.replace(".", "/")
    try:
        return p.read_text(encoding="utf-8").strip()
    except OSError:
        return default


def read_meminfo() -> Dict[str, int]:
    info: Dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                info[parts[0].rstrip(":")] = int(parts[1])  # kB
    except OSError:
        pass
    return info


def read_psi(resource: str) -> Dict[str, float]:
    out = {"some_avg10": 0.0, "some_avg60": 0.0, "full_avg10": 0.0, "full_avg60": 0.0}
    p = Path(f"/proc/pressure/{resource}")
    if not p.exists():
        return out
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            tokens = line.split()
            if not tokens:
                continue
            kind = tokens[0]
            for tok in tokens[1:]:
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    if k in ("avg10", "avg60") and kind in ("some", "full"):
                        out[f"{kind}_{k}"] = float(v)
    except Exception:
        pass
    return out


def read_swap_stats() -> Dict[str, Any]:
    devices: List[Dict[str, Any]] = []
    zram_orig_kb = 0
    zram_compr_kb = 0
    zram_mem_kb = 0
    zram_total_kb = 0
    zram_used_kb = 0
    zram_algo = "none"
    disk_swap_used_kb = 0
    disk_swap_total_kb = 0
    has_rotational_swap = False

    try:
        lines = Path("/proc/swaps").read_text(encoding="utf-8").splitlines()[1:]
        for line in lines:
            parts = line.split()
            if len(parts) < 5:
                continue
            name, stype, size_kb, used_kb, prio = parts[0], parts[1], int(parts[2]), int(parts[3]), int(parts[4])
            is_zram = name.startswith("/dev/zram")
            devices.append({"name": name, "type": stype, "size_kb": size_kb, "used_kb": used_kb, "prio": prio, "is_zram": is_zram})
            if is_zram:
                zram_total_kb += size_kb
                zram_used_kb += used_kb
            else:
                disk_swap_total_kb += size_kb
                disk_swap_used_kb += used_kb
    except Exception:
        pass

    mm_stat = Path("/sys/block/zram0/mm_stat")
    if mm_stat.exists():
        try:
            vals = [int(x) for x in mm_stat.read_text(encoding="utf-8").split()]
            if len(vals) >= 3:
                zram_orig_kb = vals[0] // 1024
                zram_compr_kb = vals[1] // 1024
                zram_mem_kb = vals[2] // 1024
        except Exception:
            pass
    comp_algo = Path("/sys/block/zram0/comp_algorithm")
    if comp_algo.exists():
        try:
            txt = comp_algo.read_text(encoding="utf-8")
            for tok in txt.split():
                if tok.startswith("[") and tok.endswith("]"):
                    zram_algo = tok[1:-1]
                    break
        except Exception:
            pass

    for block in Path("/sys/block").glob("sd*"):
        rot = block / "queue" / "rotational"
        if rot.exists():
            try:
                if rot.read_text().strip() == "1":
                    has_rotational_swap = True
                    break
            except OSError:
                pass

    ratio = (zram_orig_kb / zram_compr_kb) if zram_compr_kb > 0 else 1.0
    zram_used_pct = round(zram_used_kb * 100.0 / zram_total_kb, 1) if zram_total_kb > 0 else 0.0
    return {
        "devices": devices,
        "zram_orig_kb": zram_orig_kb,
        "zram_compr_kb": zram_compr_kb,
        "zram_mem_kb": zram_mem_kb,
        "zram_total_kb": zram_total_kb,
        "zram_used_kb": zram_used_kb,
        "zram_used_pct": zram_used_pct,
        "zram_ratio": round(ratio, 2),
        "zram_algo": zram_algo,
        "disk_swap_used_kb": disk_swap_used_kb,
        "disk_swap_total_kb": disk_swap_total_kb,
        "has_rotational_swap": has_rotational_swap,
    }


_KERNEL_STATUS_CACHE: Dict[str, Any] = {}


def detect_kernel_tuning_status(swap: Optional[Dict[str, Any]] = None, max_age: float = 0.0) -> Dict[str, Any]:
    import time

    now = time.monotonic()
    if max_age > 0.0 and _KERNEL_STATUS_CACHE.get("data") is not None and (now - _KERNEL_STATUS_CACHE.get("ts", 0.0)) < max_age:
        return dict(_KERNEL_STATUS_CACHE["data"])

    swappiness = int(read_sysctl("vm.swappiness", "60") or 60)
    vfs_cp = int(read_sysctl("vm.vfs_cache_pressure", "100") or 100)
    dirty_bytes = int(read_sysctl("vm.dirty_bytes", "0") or 0)
    swap = swap if swap is not None else read_swap_stats()
    mglru_path = Path("/sys/kernel/mm/lru_gen/min_ttl_ms")
    min_ttl_ms = int(mglru_path.read_text(encoding="utf-8").strip() or 0) if mglru_path.exists() else 1000
    hwp_path = Path("/sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost")
    hwp_boost = int(hwp_path.read_text(encoding="utf-8").strip() or 0) if hwp_path.exists() else 1
    has_zram = any(d["is_zram"] for d in swap["devices"])
    swappiness_ok = swappiness <= 25 if swap["disk_swap_total_kb"] > 0 else swappiness >= 80
    tuned = has_zram and swappiness_ok and dirty_bytes >= 134217728 and vfs_cp <= 75 and min_ttl_ms >= 500
    data = {
        "tuned": tuned,
        "swappiness": swappiness,
        "vfs_cache_pressure": vfs_cp,
        "dirty_bytes": dirty_bytes,
        "min_ttl_ms": min_ttl_ms,
        "hwp_dynamic_boost": hwp_boost,
        "zram_algo": swap["zram_algo"],
        "has_zram": has_zram,
        "disk_swap_prio_ok": all((d["prio"] <= 0) for d in swap["devices"] if not d["is_zram"]),
    }
    _KERNEL_STATUS_CACHE["ts"] = now
    _KERNEL_STATUS_CACHE["data"] = data
    return dict(data)


def generate_universal_kernel_script(target_user: Optional[str] = None) -> str:
    """Builds a distro-agnostic, crash-safe root setup script for sysctl/zram/IO-scheduler/limits/RAPL."""
    raw_user = (target_user or os.environ.get("USER") or "root").strip()
    user = raw_user if all(c.isalnum() or c in "._-" for c in raw_user) else "root"
    return f"""#!/usr/bin/env bash
set -euo pipefail

if [ "${{EUID:-$(id -u)}}" -ne 0 ]; then
  echo "Must run as root."
  exit 1
fi

echo "[1/6] Applying low-stutter macOS-style sysctl profile..."
HAS_DISK_SWAP=0
if awk 'NR>1 && $1 !~ /^\\/dev\\/zram/' /proc/swaps | grep -q .; then
  HAS_DISK_SWAP=1
fi

# Keep swappiness very low (10) when disk swap exists so active apps stay out of slow disk swap.
SWAPPINESS=120
if [ "$HAS_DISK_SWAP" -eq 1 ]; then
  SWAPPINESS=10
fi

rm -f /etc/sysctl.d/90-ram-management-plus.conf
cat >/etc/sysctl.d/99-zz-ram-management-plus.conf <<EOF
# RAM MANAGEMENT++ universal Linux memory & I/O latency profile
vm.swappiness = $SWAPPINESS
vm.page-cluster = 0
vm.vfs_cache_pressure = 50
vm.watermark_boost_factor = 0
vm.watermark_scale_factor = 150
vm.dirty_background_bytes = 33554432
vm.dirty_bytes = 268435456
vm.max_map_count = 1048576
fs.inotify.max_user_watches = 524288
EOF

for legacy in /etc/sysctl.d/99-zram-optimization.conf /etc/sysctl.d/99-swappiness.conf; do
  if [ -f "$legacy" ]; then
    sed -i -E 's/^(vm\\.(swappiness|vfs_cache_pressure|dirty_ratio|dirty_background_ratio|dirty_bytes|dirty_background_bytes).*)/# \\1 (overridden by 99-zz-ram-management-plus.conf)/' "$legacy" || true
  fi
done
sysctl --system >/dev/null 2>&1 || sysctl -p /etc/sysctl.d/99-zz-ram-management-plus.conf >/dev/null || true

echo "[2/6] Writing LZ4 zram configuration (crash-safe: never restarts active zram)..."
NEEDS_REBOOT=0
if [ -f /etc/default/zramswap ]; then
  cat >/etc/default/zramswap <<'EOF'
ALGO=lz4
PERCENT=75
PRIORITY=100
EOF
  if ! grep -q '/dev/zram' /proc/swaps; then
    systemctl restart zramswap.service || true
  elif ! grep -q '\\[lz4\\]' /sys/block/zram0/comp_algorithm 2>/dev/null; then
    NEEDS_REBOOT=1
  fi
elif [ -d /etc/systemd ] && (command -v zramctl >/dev/null 2>&1 || modprobe zram >/dev/null 2>&1); then
  if [ -d /usr/lib/systemd/zram-generator.conf.d ] || command -v systemd-zram-setup >/dev/null 2>&1; then
    mkdir -p /etc/systemd
    cat >/etc/systemd/zram-generator.conf <<'EOF'
[zram0]
zram-size = min(ram * 0.75, 6144)
compression-algorithm = lz4
swap-priority = 100
EOF
    systemctl daemon-reload || true
    if ! grep -q '/dev/zram' /proc/swaps; then
      NEEDS_REBOOT=1
    fi
  elif command -v modprobe >/dev/null 2>&1; then
    cat >/usr/local/bin/ramplus-zram-setup <<'EOS'
#!/usr/bin/env bash
set -euo pipefail
grep -q '/dev/zram0' /proc/swaps && exit 0
modprobe zram || true
[ -b /dev/zram0 ] || exit 0
TOTAL_KB=$(awk '/MemTotal:/{{print $2}}' /proc/meminfo)
ZSIZE=$((TOTAL_KB * 3 * 1024 / 4))
MAX_SIZE=$((6144 * 1024 * 1024))
[ "$ZSIZE" -gt "$MAX_SIZE" ] && ZSIZE="$MAX_SIZE"
echo lz4 >/sys/block/zram0/comp_algorithm 2>/dev/null || true
echo "$ZSIZE" >/sys/block/zram0/disksize
mkswap /dev/zram0 >/dev/null
swapon -p 100 /dev/zram0
EOS
    chmod 0755 /usr/local/bin/ramplus-zram-setup
    cat >/etc/systemd/system/ramplus-zram.service <<'EOS'
[Unit]
Description=RAM MANAGEMENT++ Persistent LZ4 zram Swap
After=local-fs.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/ramplus-zram-setup
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOS
    systemctl daemon-reload || true
    systemctl enable ramplus-zram.service || true
    if ! grep -q '/dev/zram0' /proc/swaps; then
      /usr/local/bin/ramplus-zram-setup || true
    fi
  fi
fi

echo "[3/6] Setting disk swap to emergency-only (pri=0) & draining leaked HDD pages if safe..."
if [ -f /etc/fstab ] && grep -q '^/swapfile ' /etc/fstab; then
  sed -i 's|^/swapfile .*|/swapfile none swap sw,pri=0 0 0|' /etc/fstab
fi
SWAP_USED_KB=$(awk '$1=="/swapfile"{{print $4}}' /proc/swaps || echo 0)
RECLAIMABLE_KB=$(awk '/^(MemFree|Cached):/{{sum+=$2}} END{{print sum+0}}' /proc/meminfo)
if [ "${{SWAP_USED_KB:-0}}" -gt 0 ] && [ "$RECLAIMABLE_KB" -gt $((SWAP_USED_KB + 524288)) ]; then
  swapoff /swapfile && swapon -p 0 /swapfile || true
elif awk '$1=="/swapfile" && $4==0 && $5!=0 {{found=1}} END {{exit !found}}' /proc/swaps; then
  swapoff /swapfile && swapon -p 0 /swapfile || true
fi

echo "[4/6] Granting user process priority & cgroup2 CPU/IO/memory delegation (nice -10)..."
mkdir -p /etc/security/limits.d /etc/systemd/system/user@.service.d
cat >/etc/security/limits.d/90-ram-management-plus.conf <<EOF
{user} - nice -10
{user} - nofile 65536
EOF
cat >/etc/systemd/system/user@.service.d/99-ram-management-plus.conf <<'EOF'
[Service]
Delegate=cpu cpuset io memory pids
LimitNICE=-10
LimitNOFILE=65536
EOF
systemctl daemon-reload || true

echo "[5/6] Tuning block I/O scheduler (BFQ + 1 MiB readahead on HDD) to stop close/launch stalls..."
modprobe bfq 2>/dev/null || true
mkdir -p /etc/udev/rules.d
cat >/etc/udev/rules.d/60-ramplus-io-scheduler.rules <<'EOF'
# RAM MANAGEMENT++: interactive BFQ scheduler + sequential readahead on rotational HDDs
ACTION=="add|change", KERNEL=="sd[a-z]|hd[a-z]", ATTR{{queue/rotational}}=="1", ATTR{{queue/scheduler}}="bfq", ATTR{{queue/read_ahead_kb}}="1024", ATTR{{queue/nr_requests}}="256"
ACTION=="add|change", KERNEL=="sd[a-z]|nvme[0-9]*", ATTR{{queue/rotational}}=="0", ATTR{{queue/read_ahead_kb}}="256"
EOF
for q in /sys/block/*/queue; do
  dev=$(basename "$(dirname "$q")")
  case "$dev" in zram*|loop*|ram*|sr*) continue ;; esac
  if [ "$(cat "$q/rotational" 2>/dev/null || echo 0)" = "1" ]; then
    echo bfq >"$q/scheduler" 2>/dev/null || true
    echo 1024 >"$q/read_ahead_kb" 2>/dev/null || true
    echo 256 >"$q/nr_requests" 2>/dev/null || true
  else
    echo 256 >"$q/read_ahead_kb" 2>/dev/null || true
  fi
done
if [ -f /sys/kernel/mm/lru_gen/min_ttl_ms ]; then
  echo 1000 >/sys/kernel/mm/lru_gen/min_ttl_ms 2>/dev/null || true
  mkdir -p /etc/tmpfiles.d
  cat >/etc/tmpfiles.d/99-ramplus-mglru.conf <<'EOF'
# RAM MANAGEMENT++: protect active working-set pages from immediate eviction
w /sys/kernel/mm/lru_gen/min_ttl_ms - - - - 1000
EOF
fi
if [ -f /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost ]; then
  echo 1 >/sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost 2>/dev/null || true
  mkdir -p /etc/tmpfiles.d
  cat >/etc/tmpfiles.d/99-ramplus-hwp.conf <<'EOF'
# RAM MANAGEMENT++: fast Intel HWP boost ramp on I/O wakeups & UI clicks
w /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost - - - - 1
EOF
fi

echo "[6/6] Raising Dell AC unthrottle power cap (if present)..."
if [ -f /usr/local/bin/dell-ac-unthrottle.py ]; then
  sed -i 's/safe_temp() >= 88\\.0/safe_temp() >= 85.0/g' /usr/local/bin/dell-ac-unthrottle.py
  sed -i 's/15000000/20000000/g' /usr/local/bin/dell-ac-unthrottle.py
  systemctl restart dell-ac-unthrottle.service || true
fi

if [ "$NEEDS_REBOOT" -eq 1 ]; then
  echo "Done! Reboot once so LZ4 zram sizing takes effect cleanly."
else
  echo "Done! All kernel optimizations are active right now."
fi
"""


def run_kernel_install_interactive(use_pkexec: bool = True) -> subprocess.CompletedProcess:
    script_text = generate_universal_kernel_script()
    tmp_path = Path(f"/tmp/ramplus-kernel-{os.getpid()}.sh")
    tmp_path.write_text(script_text, encoding="utf-8")
    os.chmod(tmp_path, 0o755)
    try:
        if os.geteuid() == 0:
            return subprocess.run(["bash", str(tmp_path)], capture_output=True, text=True)
        if use_pkexec and shutil.which("pkexec"):
            return subprocess.run(["pkexec", "bash", str(tmp_path)], capture_output=True, text=True)
        return subprocess.run(["sudo", "bash", str(tmp_path)], text=True)
    finally:
        tmp_path.unlink(missing_ok=True)
