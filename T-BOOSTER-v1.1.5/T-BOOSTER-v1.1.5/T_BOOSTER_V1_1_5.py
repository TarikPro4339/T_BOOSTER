# -*- coding: utf-8 -*-
from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import datetime as dt
import json
import math
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import traceback
import uuid
import webbrowser
import winreg
from functools import lru_cache
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
try:
    from PIL import Image, ImageTk, ImageDraw, ImageFilter, ImageFont
except Exception:
    Image = None
    ImageTk = None
    ImageDraw = None
    ImageFilter = None
    ImageFont = None


APP_NAME = "T-BOOSTER"
VERSION = "1.1.5"
VERSION_LABEL = f"v{VERSION}"
BUTTON_BLUE = "#1b4f8f"
BUTTON_HOVER = "#1f5b99"
BUTTON_ACTIVE = "#153b6b"
BUTTON_TEXT = "#ffffff"
AUTHOR = "TarikPro43391"
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import tb_tools as v49tools
import tb_suite as v50tools
import tb_features as tbf
from tb_release_ui import StartupScene, ReleaseUi
from tb_goodbyedpi import TemporaryGoodbyeDpi
from tb_preferences import Preferences
from tb_ui_bars import RoundedPanel, RoundedProgress, configure_scrollbars
from tb_ui_bars import paint_edge as _paint_edge, render_round_rect as _render_round_rect
from tb_ui_icons import render_line_icon

try:
    import tb_core as core
except Exception:
    details = traceback.format_exc()
    try:
        ctypes.windll.user32.MessageBoxW(
            None,
            details,
            "T-BOOSTER — Core Modülü Hatası (tb_core.py bulunamadı veya bozuk)",
            0x10,
        )
    except Exception:
        pass
    raise
try:
    import psutil  # type: ignore
except Exception:
    psutil = None

LOGO_FILE = APP_DIR / "TB_logo.png"
NVIDIA_ICON_FILE = APP_DIR / "TB_nvidia_card_56.png"
AMD_ICON_FILE = APP_DIR / "TB_amd_card_56.png"
INTEL_ICON_FILE = APP_DIR / "tb_driver_icons" / "intel.png"
APP_ICON_FILE = APP_DIR / "TB.ico"
DRIVER_ICONS_DIR = APP_DIR / "tb_driver_icons"
GAME_ICON_FILES = {
    "roblox": APP_DIR / "TB_roblox_icon.png",
    "valorant": APP_DIR / "TB_valorant_icon.png",
    "cs2": APP_DIR / "TB_cs2_icon.png",
    "minecraft": APP_DIR / "TB_minecraft_icon.png",
    "fortnite": APP_DIR / "TB_fortnite_icon.png",
}
_MUTEX_HANDLE = None
_LAST_CPU_TIMES = None
_CPU_SAMPLE_LOCK = threading.Lock()


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def _ft_value(ft: FILETIME) -> int:
    return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def ensure_admin() -> None:
    if is_admin():
        return
    if getattr(sys, "frozen", False):
        executable = sys.executable
        params = subprocess.list2cmdline(sys.argv[1:])
    else:
        executable = sys.executable
        params = subprocess.list2cmdline([str(Path(__file__).resolve()), *sys.argv[1:]])
    result = ctypes.windll.shell32.ShellExecuteW(None, "runas", executable, params, str(APP_DIR), 1)
    if result <= 32:
        raise RuntimeError(f"Yönetici izni alınamadı. Windows hata kodu: {result}")
    raise SystemExit(0)


def acquire_single_instance() -> bool:
    global _MUTEX_HANDLE
    try:
        _MUTEX_HANDLE = ctypes.windll.kernel32.CreateMutexW(None, False, "T_BOOSTER_SINGLE_INSTANCE")
        return bool(_MUTEX_HANDLE) and ctypes.windll.kernel32.GetLastError() != 183
    except Exception:
        return True


def run_text_command(args: list[str], timeout: int = 8) -> str:
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=flags, errors="ignore")
        return (result.stdout or "").strip()
    except Exception:
        return ""


def run_powershell_json(script: str, timeout: int = 12):
    """Run a PowerShell script block that ends by piping to ConvertTo-Json,
    and return the parsed Python object. The JSON text is base64/UTF-8
    wrapped on the PowerShell side, so parsing never depends on the active
    console code page — this is what used to make BIOS/motherboard/CPU text
    come back empty or garbled on some (especially non-English) Windows
    installs. `script` is used completely unmodified; nothing here is exec'd
    as code, it only carries plain JSON text through the pipe safely."""
    wrapped = (
        "$__json = & {\n" + script + "\n}\n"
        "[Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes([string]$__json))"
    )
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        result = subprocess.run(
            ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", wrapped],
            capture_output=True, text=True, timeout=timeout, creationflags=flags, errors="ignore",
        )
        encoded = (result.stdout or "").strip()
        if not encoded:
            return None
        raw = base64.b64decode(encoded, validate=False).decode("utf-8", errors="replace")
        return json.loads(raw)
    except Exception:
        return None

def set_roblox_framerate_cap(cap: int = 9999, settings_path: str | Path | None = None) -> dict:
    """Safely update Roblox GlobalBasicSettings_13.xml and keep a timestamped backup."""
    try:
        cap = int(cap)
    except (TypeError, ValueError):
        raise ValueError("FPS sınırı geçerli bir sayı olmalı.")
    if not 1 <= cap <= 999999:
        raise ValueError("FPS sınırı 1 ile 999999 arasında olmalı.")

    local_appdata = os.environ.get("LOCALAPPDATA", "").strip()
    target = Path(settings_path) if settings_path else Path(local_appdata) / "Roblox" / "GlobalBasicSettings_13.xml"
    if not target.exists():
        raise FileNotFoundError(
            "GlobalBasicSettings_13.xml bulunamadı. Roblox'u aç, Ayarlar > Maksimum Kare Hızı bölümünü "
            "önce 60 FPS yap, Roblox'u tamamen kapat ve düğmeye tekrar bas."
        )

    raw = target.read_bytes()
    encoding = "utf-8"
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        encoding = "utf-16"
    elif raw.startswith(b"\xef\xbb\xbf"):
        encoding = "utf-8-sig"

    try:
        content = raw.decode(encoding)
    except UnicodeDecodeError:
        decoded = None
        for candidate in ("utf-8-sig", "utf-16", "cp1254", "latin-1"):
            try:
                decoded = raw.decode(candidate)
                encoding = candidate
                break
            except UnicodeDecodeError:
                continue
        if decoded is None:
            raise RuntimeError("Roblox ayar dosyasının metin kodlaması okunamadı.")
        content = decoded

    pattern = re.compile(
        r'(<(?:int|int64)\b[^>]*\bname\s*=\s*["\']FramerateCap["\'][^>]*>)\s*(-?\d+)\s*(</(?:int|int64)>)',
        re.IGNORECASE,
    )
    match = pattern.search(content)
    if not match:
        raise RuntimeError(
            "FramerateCap satırı bulunamadı. Roblox'u açıp FPS ayarını önce 60 yap, oyunu tamamen kapat ve tekrar dene."
        )

    old_cap = int(match.group(2))
    updated = pattern.sub(lambda m: f"{m.group(1)}{cap}{m.group(3)}", content, count=1)

    timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = target.with_name(f"{target.stem}.TB_BACKUP_{timestamp}{target.suffix}")
    shutil.copy2(target, backup)

    temp_path = target.with_name(f"{target.name}.tb_tmp")
    try:
        temp_path.write_bytes(updated.encode(encoding))
        os.replace(temp_path, target)
    finally:
        try:
            if temp_path.exists():
                temp_path.unlink()
        except Exception:
            pass

    verification = target.read_bytes().decode(encoding, errors="strict")
    verify_match = pattern.search(verification)
    if not verify_match or int(verify_match.group(2)) != cap:
        try:
            shutil.copy2(backup, target)
        except Exception:
            pass
        raise RuntimeError("FPS değeri doğrulanamadığı için eski Roblox ayarı geri yüklendi.")

    return {
        "path": str(target),
        "backup": str(backup),
        "old_cap": old_cap,
        "new_cap": cap,
        "changed": old_cap != cap,
    }


def _read_windows_system_times():
    try:
        idle = FILETIME()
        kernel = FILETIME()
        user = FILETIME()
        ok = ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle),
            ctypes.byref(kernel),
            ctypes.byref(user),
        )
        if not ok:
            return None
        return (_ft_value(idle), _ft_value(kernel), _ft_value(user))
    except Exception:
        return None


def _cpu_usage_windows_api(sample_seconds: float = 0.18):
    # İlk çağrıda bile gerçek örnek üretmek için iki Windows API ölçümü alır.
    with _CPU_SAMPLE_LOCK:
        first = _read_windows_system_times()
        if first is None:
            return None
        time.sleep(max(0.08, float(sample_seconds)))
        second = _read_windows_system_times()
        if second is None:
            return None

    idle_delta = second[0] - first[0]
    kernel_delta = second[1] - first[1]
    user_delta = second[2] - first[2]
    total_delta = kernel_delta + user_delta
    if total_delta <= 0 or idle_delta < 0:
        return None
    busy_delta = max(0, total_delta - idle_delta)
    return max(0.0, min(100.0, busy_delta * 100.0 / total_delta))


def _cpu_usage_windows_counter():
    script = r'''
$ErrorActionPreference = 'SilentlyContinue'
$value = Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor |
    Where-Object { $_.Name -eq '_Total' } |
    Select-Object -First 1 -ExpandProperty PercentProcessorTime
if ($null -ne $value) {
    [Console]::WriteLine(
        ([double]$value).ToString(
            '0.0',
            [Globalization.CultureInfo]::InvariantCulture
        )
    )
}
'''
    output = run_text_command(
        [
            'powershell.exe', '-NoLogo', '-NoProfile', '-NonInteractive',
            '-ExecutionPolicy', 'Bypass', '-Command', script,
        ],
        timeout=5,
    )
    try:
        return max(0.0, min(100.0, float(output.splitlines()[-1].strip())))
    except Exception:
        return None


def cpu_usage_percent() -> float:
    api_value = _cpu_usage_windows_api()
    if api_value is not None:
        return api_value

    if psutil:
        try:
            value = float(psutil.cpu_percent(interval=0.18))
            return max(0.0, min(100.0, value))
        except Exception:
            pass

    counter_value = _cpu_usage_windows_counter()
    if counter_value is not None:
        return counter_value
    return 0.0


def memory_info() -> dict:
    if psutil:
        try:
            mem = psutil.virtual_memory()
            return {
                "percent": float(mem.percent),
                "total_gb": mem.total / (1024 ** 3),
                "used_gb": mem.used / (1024 ** 3),
                "free_gb": mem.available / (1024 ** 3),
            }
        except Exception:
            pass
    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    try:
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        if ok:
            total = int(status.ullTotalPhys)
            free = int(status.ullAvailPhys)
            used = max(0, total - free)
            return {
                "percent": float(status.dwMemoryLoad),
                "total_gb": total / (1024 ** 3),
                "used_gb": used / (1024 ** 3),
                "free_gb": free / (1024 ** 3),
            }
    except Exception:
        pass
    return {"percent": 0.0, "total_gb": 0.0, "used_gb": 0.0, "free_gb": 0.0}


def disk_info(path: str = "C:\\") -> dict:
    try:
        total, used, free = shutil.disk_usage(path)
        return {
            "percent": (used / total * 100.0) if total else 0.0,
            "total_gb": total / (1024 ** 3),
            "used_gb": used / (1024 ** 3),
            "free_gb": free / (1024 ** 3),
        }
    except Exception:
        return {"percent": 0.0, "total_gb": 0.0, "used_gb": 0.0, "free_gb": 0.0}


def cpu_temp_c():
    if psutil:
        try:
            all_temps = psutil.sensors_temperatures()
            for entries in all_temps.values():
                for entry in entries:
                    current = getattr(entry, "current", None)
                    if current is not None and 0 < float(current) < 150:
                        return float(current)
        except Exception:
            pass
    output = run_text_command([
        "wmic", "/namespace:\\\\root\\wmi", "PATH", "MSAcpi_ThermalZoneTemperature",
        "get", "CurrentTemperature", "/value",
    ])
    for raw in re.findall(r"CurrentTemperature=(\d+)", output):
        value = int(raw) / 10.0 - 273.15
        if 0 < value < 150:
            return value
    return None


def _friendly_gpu_engine_name(name: str | None) -> str | None:
    if not name:
        return None

    clean = str(name).strip().replace("_", " ")
    replacements = {
        "VideoEncode": "Video Encode",
        "VideoDecode": "Video Decode",
        "VideoProcessing": "Video Processing",
        "Compute 0": "Compute",
        "Compute 1": "Compute",
    }
    for source, target in replacements.items():
        clean = clean.replace(source, target)

    clean = re.sub(r"(?i)video\s*encode", "Video Encode", clean)
    clean = re.sub(r"(?i)video\s*decode", "Video Decode", clean)
    clean = re.sub(r"(?i)video\s*processing", "Video Processing", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean or None


def windows_gpu_engine_usage() -> tuple[float | None, str | None]:
    # Task Manager'a yakın GPU yüzdesi için işlem başına sayaçları
    # fiziksel GPU ve motor türüne göre toplar, en yoğun motoru döndürür.
    script = r'''
$ErrorActionPreference = 'SilentlyContinue'
$rows = Get-CimInstance `
    -Namespace root\cimv2 `
    -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine

$totals = @{}
foreach ($row in $rows) {
    $name = [string]$row.Name
    $value = [double]$row.UtilizationPercentage
    if ($value -lt 0) { continue }

    $engine = $null
    $key = $null
    if ($name -match 'luid_(.+?)_phys_(\d+)_eng_\d+_engtype_(.+)$') {
        $engine = $Matches[3]
        $key = "$($Matches[1])|$($Matches[2])|$engine"
    }
    elseif ($name -match 'engtype_(.+)$') {
        $engine = $Matches[1]
        $key = $engine
    }

    if ([string]::IsNullOrWhiteSpace($key)) { continue }
    if (-not $totals.ContainsKey($key)) { $totals[$key] = 0.0 }
    $totals[$key] = [double]$totals[$key] + $value
}

$bestValue = -1.0
$bestName = ''
foreach ($key in $totals.Keys) {
    $value = [Math]::Min(100.0, [double]$totals[$key])
    if ($value -gt $bestValue) {
        $bestValue = $value
        $bestName = [string]$key
    }
}

if ($bestValue -ge 0) {
    $engine = ($bestName -split '\|')[-1]
    $number = $bestValue.ToString('0.0', [Globalization.CultureInfo]::InvariantCulture)
    [Console]::WriteLine($number + '|' + $engine)
}
'''

    output = run_text_command(
        [
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ],
        timeout=5,
    )
    if not output:
        return None, None

    line = output.splitlines()[-1].strip()
    if "|" not in line:
        return None, None

    raw_percent, raw_engine = line.split("|", 1)
    try:
        percent = max(0.0, min(100.0, float(raw_percent.strip())))
    except (TypeError, ValueError):
        return None, None

    return percent, _friendly_gpu_engine_name(raw_engine)


def gpu_info() -> dict:
    engine_percent, engine_name = windows_gpu_engine_usage()

    nv_percent = None
    temp = None
    vram_used = None
    vram_total = None
    gpu_name = None

    output = run_text_command([
        "nvidia-smi",
        "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total,name",
        "--format=csv,noheader,nounits",
    ])
    if output:
        line = output.splitlines()[0]
        parts = [item.strip() for item in line.split(",")]
        if len(parts) >= 5:
            try:
                nv_percent = float(parts[0])
            except (TypeError, ValueError):
                nv_percent = None
            try:
                temp = float(parts[1])
            except (TypeError, ValueError):
                temp = None
            try:
                vram_used = float(parts[2])
                vram_total = float(parts[3])
            except (TypeError, ValueError):
                vram_used = None
                vram_total = None
            gpu_name = parts[4] or None

    percent = engine_percent if engine_percent is not None else nv_percent
    source = "Windows GPU Engine" if engine_percent is not None else (
        "nvidia-smi" if nv_percent is not None else None
    )
    return {
        "percent": percent,
        "engine": engine_name,
        "source": source,
        "nvidia_percent": nv_percent,
        "temp": temp,
        "vram_used": vram_used,
        "vram_total": vram_total,
        "name": gpu_name,
    }


def collect_metrics() -> dict:
    return {
        "cpu": {"percent": cpu_usage_percent(), "temp": cpu_temp_c()},
        "ram": memory_info(),
        "disk": disk_info(),
        "gpu": gpu_info(),
    }


def memory_profile_info() -> dict:
    script = r'''
$ErrorActionPreference = 'SilentlyContinue'
$memory = @(Get-CimInstance Win32_PhysicalMemory | Select-Object DeviceLocator, BankLabel, Manufacturer, PartNumber, Speed, ConfiguredClockSpeed, Capacity)
$board = Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer, Product
$bios = Get-CimInstance Win32_BIOS | Select-Object SMBIOSBIOSVersion
[PSCustomObject]@{ Memory = $memory; Board = $board; BIOS = $bios } | ConvertTo-Json -Depth 5 -Compress
'''
    raw = run_powershell_json(script, timeout=12)
    if raw is None:
        return {"ok": False, "error": "RAM ve anakart bilgileri Windows tarafından okunamadı."}

    memory = raw.get("Memory") or []
    if isinstance(memory, dict):
        memory = [memory]
    modules, part_numbers, manufacturers = [], set(), set()
    configured_speeds, rated_speeds = set(), set()
    total_bytes = 0
    for index, item in enumerate(memory, start=1):
        manufacturer = str(item.get("Manufacturer") or "Bilinmiyor").strip()
        part_number = str(item.get("PartNumber") or "Bilinmiyor").strip()
        locator = str(item.get("DeviceLocator") or item.get("BankLabel") or f"Modül {index}").strip()
        try: capacity = int(item.get("Capacity") or 0)
        except Exception: capacity = 0
        try: speed = int(item.get("Speed") or 0)
        except Exception: speed = 0
        try: configured = int(item.get("ConfiguredClockSpeed") or speed or 0)
        except Exception: configured = speed
        total_bytes += capacity
        if manufacturer != "Bilinmiyor": manufacturers.add(manufacturer.casefold())
        if part_number != "Bilinmiyor": part_numbers.add(part_number.casefold())
        if configured: configured_speeds.add(configured)
        if speed: rated_speeds.add(speed)
        modules.append({
            "locator": locator, "manufacturer": manufacturer, "part_number": part_number,
            "capacity_gb": capacity/(1024**3) if capacity else 0,
            "configured_mhz": configured, "rated_mhz": speed,
        })
    board = raw.get("Board") or {}
    bios = raw.get("BIOS") or {}
    board_text = " ".join(p for p in (str(board.get("Manufacturer") or "").strip(), str(board.get("Product") or "").strip()) if p) or "Anakart bilgisi okunamadı"
    bios_text = str(bios.get("SMBIOSBIOSVersion") or "Okunamadı").strip()
    mixed = len(part_numbers)>1 or len(manufacturers)>1 or len(configured_speeds)>1 or len(rated_speeds)>1
    configured_max = max(configured_speeds) if configured_speeds else 0
    rated_max = max(rated_speeds) if rated_speeds else 0
    if mixed:
        profile_hint = "Karışık RAM algılandı. D.O.C.P./XMP açılırsa doğrudan en yüksek frekans yerine 3000–3200 MHz gibi daha temkinli bir değerle stabilite testi yapılmalı."
    elif configured_max >= 3000:
        profile_hint = f"RAM şu anda {configured_max} MHz civarında çalışıyor. Yüksek bellek profili etkin olabilir; kesin durum BIOS'tan doğrulanır."
    elif rated_max and configured_max and rated_max > configured_max:
        profile_hint = f"Modül {rated_max} MHz bildiriyor ancak sistem {configured_max} MHz kullanıyor. D.O.C.P./XMP kapalı veya hız elle düşürülmüş olabilir."
    else:
        profile_hint = "Windows, D.O.C.P./XMP anahtarının açık olup olmadığını kesin olarak bildirmez. Durum BIOS içinden doğrulanmalıdır."
    module_lines = [
        f"{m['locator']} • {m['capacity_gb']:.0f} GB • {m['configured_mhz'] or '—'} MHz aktif • {m['rated_mhz'] or '—'} MHz bildirilen • {m['manufacturer']} • {m['part_number']}"
        for m in modules
    ]
    return {
        "ok": True, "board": board_text, "bios": bios_text, "module_count": len(modules),
        "total_gb": total_bytes/(1024**3) if total_bytes else 0,
        "configured_mhz": configured_max, "rated_mhz": rated_max, "mixed": mixed,
        "profile_hint": profile_hint, "modules_text": "\n".join(module_lines) or "RAM modülü bulunamadı.",
    }



GPU_DRIVER_URLS = {
    "nvidia": "https://www.nvidia.com/en-us/drivers/",
    "amd": "https://www.amd.com/en/support/download/drivers.html",
    "intel": "https://www.intel.com/content/www/us/en/support/detect.html",
}

MOTHERBOARD_SUPPORT_URLS = {
    "asus": "https://www.asus.com/support/download-center/",
    "msi": "https://www.msi.com/support/download",
    "gigabyte": "https://www.gigabyte.com/Support",
    "asrock": "https://www.asrock.com/support/index.asp",
    "biostar": "https://www.biostar.com.tw/app/en/support/download.php",
    "evga": "https://www.evga.com/support/download/",
    "dell": "https://www.dell.com/support/home/drivers",
    "hp": "https://support.hp.com/drivers",
    "lenovo": "https://pcsupport.lenovo.com/",
    "acer": "https://www.acer.com/us-en/support/drivers-and-manuals",
}

OFFICIAL_DRIVER_HOSTS = (
    "nvidia.com", "amd.com", "intel.com", "asus.com", "msi.com",
    "gigabyte.com", "asrock.com", "biostar.com.tw", "evga.com",
    "dell.com", "hp.com", "lenovo.com", "acer.com",
)

GPU_SUBSYS_VENDOR_MAP = {
    "1043": "ASUS",
    "1458": "Gigabyte",
    "1462": "MSI",
    "1849": "ASRock",
    "3842": "EVGA",
    "1DA2": "Sapphire",
    "148C": "PowerColor",
    "1682": "XFX",
    "174B": "PC Partner",
    "19DA": "ZOTAC",
    "196E": "PNY",
    "10B0": "Gainward",
    "1569": "Palit",
    "1025": "Acer",
    "1028": "Dell",
    "103C": "HP",
    "17AA": "Lenovo",
}


def _extract_pci_subsys_vendor(pnp_device_id: str) -> str:
    value = str(pnp_device_id or "")
    match = re.search(r"SUBSYS_[0-9A-Fa-f]{4}([0-9A-Fa-f]{4})", value)
    if not match:
        return ""
    return GPU_SUBSYS_VENDOR_MAP.get(match.group(1).upper(), "")


def _normalise_vendor(value: str) -> str:
    value = (value or "").strip().casefold()
    if "nvidia" in value:
        return "nvidia"
    if "advanced micro devices" in value or "amd" in value or "radeon" in value:
        return "amd"
    if "intel" in value:
        return "intel"
    if "asustek" in value or "asus" in value:
        return "asus"
    if "micro-star" in value or value == "msi" or " msi " in f" {value} ":
        return "msi"
    if "gigabyte" in value:
        return "gigabyte"
    if "asrock" in value:
        return "asrock"
    if "biostar" in value:
        return "biostar"
    if "evga" in value:
        return "evga"
    if "dell" in value:
        return "dell"
    if "hewlett" in value or value.startswith("hp"):
        return "hp"
    if "lenovo" in value:
        return "lenovo"
    if "acer" in value:
        return "acer"
    return "unknown"


def driver_hardware_info() -> dict:
    script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$gpus = @(Get-CimInstance Win32_VideoController | Select-Object Name, AdapterCompatibility, PNPDeviceID)
$board = Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer, Product, Version, SerialNumber
[PSCustomObject]@{ GPUs = $gpus; Board = $board } | ConvertTo-Json -Depth 5 -Compress
"""
    raw = run_powershell_json(script, timeout=14)
    if raw is None:
        return {"ok": False, "error": "Ekran kartı ve anakart bilgileri Windows tarafından okunamadı."}

    gpu_rows = raw.get("GPUs") or []
    if isinstance(gpu_rows, dict):
        gpu_rows = [gpu_rows]
    gpu_names, gpu_vendors, gpu_descriptions = [], [], []
    for item in gpu_rows:
        name = str(item.get("Name") or "").strip()
        compatibility = str(item.get("AdapterCompatibility") or "").strip()
        pnp_id = str(item.get("PNPDeviceID") or "").strip()
        if name:
            gpu_names.append(name)
        vendor = _normalise_vendor(f"{compatibility} {name} {pnp_id}")
        if vendor == "unknown":
            upper_pnp = pnp_id.upper()
            if "VEN_10DE" in upper_pnp:
                vendor = "nvidia"
            elif "VEN_8086" in upper_pnp:
                vendor = "intel"
            elif "VEN_1002" in upper_pnp or "VEN_1022" in upper_pnp:
                vendor = "amd"
        partner = _extract_pci_subsys_vendor(pnp_id)
        if vendor in GPU_DRIVER_URLS and vendor not in gpu_vendors:
            gpu_vendors.append(vendor)
        desc = name or "Bilinmeyen GPU"
        if partner and partner.casefold() not in desc.casefold():
            desc = f"{partner} {desc}"
        elif compatibility and compatibility.casefold() not in desc.casefold():
            desc = f"{compatibility} {desc}"
        gpu_descriptions.append(desc)

    board = raw.get("Board") or {}
    manufacturer = str(board.get("Manufacturer") or "Bilinmiyor").strip()
    model = str(board.get("Product") or "Bilinmiyor").strip()
    version = str(board.get("Version") or "").strip()
    return {
        "ok": True,
        "gpu_names": gpu_names,
        "gpu_vendors": gpu_vendors,
        "gpu_descriptions": gpu_descriptions,
        "board_manufacturer": manufacturer,
        "board_model": model,
        "board_version": version,
        "board_vendor": _normalise_vendor(manufacturer),
    }


def motherboard_support_url(data: dict) -> str | None:
    """Return only the official support page for the detected board vendor."""
    return MOTHERBOARD_SUPPORT_URLS.get(str(data.get("board_vendor") or "unknown"))


def _complete_hardware_fallback(base: dict | None = None) -> dict:
    base = dict(base or {})
    ram_value = base.get("RAM", 0)
    module_value = base.get("Modules", 0)
    return {
        "Build": str(base.get("Build") or "?"),
        "WindowsCaption": str(base.get("WindowsCaption") or "Windows"),
        "CPU": str(base.get("CPU") or "Okunamadı"),
        "GPU": str(base.get("GPU") or "Okunamadı"),
        "GPUVendors": list(base.get("GPUVendors") or []),
        "RAM": ram_value,
        "Modules": module_value,
        "RAMText": str(base.get("RAMText") or f"{ram_value} GB • {module_value} modül"),
        "RAMModulesText": str(base.get("RAMModulesText") or "RAM modül ayrıntısı okunamadı"),
        "Board": str(base.get("Board") or "Okunamadı"),
        "BIOS": str(base.get("BIOS") or "Okunamadı"),
        "DiskText": str(base.get("DiskText") or "Disk bilgisi okunamadı"),
        "DisksDetailed": list(base.get("DisksDetailed") or []),
        "DiskProbeComplete": bool(base.get("DiskProbeComplete", False)),
    }


def _u128_le(data: bytes, offset: int) -> int:
    chunk = data[offset:offset + 16]
    if len(chunk) != 16:
        return 0
    return int.from_bytes(chunk, "little", signed=False)


def _parse_nvme_health_bytes(log: bytes) -> dict | None:
    if not isinstance(log, (bytes, bytearray)) or len(log) < 512:
        return None
    critical_warning = int(log[0])
    kelvin = int.from_bytes(log[1:3], "little", signed=False)
    temperature = round(kelvin - 273.15) if 200 <= kelvin <= 500 else None
    available_spare = int(log[3])
    spare_threshold = int(log[4])
    percentage_used = int(log[5])
    remaining = max(0, 100 - min(percentage_used, 100))
    data_units_read = _u128_le(log, 32)
    data_units_written = _u128_le(log, 48)
    controller_busy_minutes = _u128_le(log, 96)
    power_cycles = _u128_le(log, 112)
    power_on_hours = _u128_le(log, 128)
    unsafe_shutdowns = _u128_le(log, 144)
    media_errors = _u128_le(log, 160)
    error_log_entries = _u128_le(log, 176)

    if critical_warning & 0b00001100:
        health_status = "Sorunlu"
    elif critical_warning or remaining <= 10 or available_spare < spare_threshold:
        health_status = "Uyarı"
    else:
        health_status = "Sağlıklı"

    return {
        "health_percent": remaining,
        "health_status": health_status,
        "health_source": "NVMe SMART / Percentage Used",
        "percentage_used": percentage_used,
        "wear_percent": percentage_used,
        "temperature": temperature,
        "available_spare": available_spare,
        "spare_threshold": spare_threshold,
        "critical_warning": critical_warning,
        "data_read_tb": round(data_units_read * 512000 / 1_000_000_000_000, 2),
        "data_written_tb": round(data_units_written * 512000 / 1_000_000_000_000, 2),
        "controller_busy_minutes": controller_busy_minutes,
        "power_cycles": power_cycles,
        "power_on_hours": power_on_hours,
        "unsafe_shutdowns": unsafe_shutdowns,
        "media_errors": media_errors,
        "error_log_entries": error_log_entries,
    }


def read_nvme_health_log(physical_drive_index: int) -> dict | None:
    """Read the standard NVMe SMART/Health log using the Windows storage API."""
    if os.name != "nt":
        return None

    IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400
    STORAGE_DEVICE_PROTOCOL_SPECIFIC_PROPERTY = 50
    PROPERTY_STANDARD_QUERY = 0
    PROTOCOL_TYPE_NVME = 3
    NVME_DATA_TYPE_LOG_PAGE = 2
    NVME_LOG_PAGE_HEALTH_INFO = 2
    PROTOCOL_DATA_SIZE = 40
    QUERY_HEADER_SIZE = 8
    LOG_SIZE = 512
    BUFFER_SIZE = QUERY_HEADER_SIZE + PROTOCOL_DATA_SIZE + LOG_SIZE

    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    OPEN_EXISTING = 3
    FILE_ATTRIBUTE_NORMAL = 0x00000080
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    create_file.restype = wintypes.HANDLE
    device_io = kernel32.DeviceIoControl
    device_io.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    device_io.restype = wintypes.BOOL
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = [wintypes.HANDLE]
    close_handle.restype = wintypes.BOOL

    device_path = rf"\\.\PhysicalDrive{int(physical_drive_index)}"
    handle = None
    for access in (GENERIC_READ | GENERIC_WRITE, GENERIC_READ, 0):
        candidate = create_file(
            device_path,
            access,
            FILE_SHARE_READ | FILE_SHARE_WRITE,
            None,
            OPEN_EXISTING,
            FILE_ATTRIBUTE_NORMAL,
            None,
        )
        candidate_value = ctypes.cast(candidate, ctypes.c_void_p).value
        if candidate_value not in (None, INVALID_HANDLE_VALUE):
            handle = candidate
            break
    if handle is None:
        return None

    try:
        buffer = ctypes.create_string_buffer(BUFFER_SIZE)
        # STORAGE_PROPERTY_QUERY
        struct.pack_into("<II", buffer, 0, STORAGE_DEVICE_PROTOCOL_SPECIFIC_PROPERTY, PROPERTY_STANDARD_QUERY)
        # STORAGE_PROTOCOL_SPECIFIC_DATA (10 ULONG fields)
        struct.pack_into(
            "<10I",
            buffer,
            QUERY_HEADER_SIZE,
            PROTOCOL_TYPE_NVME,
            NVME_DATA_TYPE_LOG_PAGE,
            NVME_LOG_PAGE_HEALTH_INFO,
            0,
            PROTOCOL_DATA_SIZE,
            LOG_SIZE,
            0,
            0,
            0,
            0,
        )
        returned = wintypes.DWORD(0)
        ok = device_io(
            handle,
            IOCTL_STORAGE_QUERY_PROPERTY,
            buffer,
            BUFFER_SIZE,
            buffer,
            BUFFER_SIZE,
            ctypes.byref(returned),
            None,
        )
        if not ok or returned.value < QUERY_HEADER_SIZE + PROTOCOL_DATA_SIZE:
            return None

        raw = bytes(buffer[:min(BUFFER_SIZE, returned.value or BUFFER_SIZE)])
        try:
            version, descriptor_size = struct.unpack_from("<II", raw, 0)
            protocol_values = struct.unpack_from("<10I", raw, QUERY_HEADER_SIZE)
        except struct.error:
            return None
        if version < 40 or descriptor_size < 40:
            return None
        protocol_type, data_type = protocol_values[0], protocol_values[1]
        data_offset, data_length = protocol_values[4], protocol_values[5]
        if protocol_type != PROTOCOL_TYPE_NVME or data_type != NVME_DATA_TYPE_LOG_PAGE:
            return None
        if data_offset < PROTOCOL_DATA_SIZE or data_length < LOG_SIZE:
            return None
        data_start = QUERY_HEADER_SIZE + data_offset
        if data_start + LOG_SIZE > len(raw):
            return None
        log = raw[data_start:data_start + LOG_SIZE]

        return _parse_nvme_health_bytes(log)
    except Exception as exc:
        core.log_line(f"NVMe SMART sorgusu başarısız (Disk {physical_drive_index}): {exc}")
        return None
    finally:
        try:
            close_handle(handle)
        except Exception:
            pass


def _smart_raw_value(raw_bytes) -> int:
    try:
        values = bytes(int(value) & 0xFF for value in raw_bytes)
    except Exception:
        return 0
    return int.from_bytes(values[:6].ljust(6, b"\x00"), "little", signed=False)


def _parse_ata_smart_attributes(vendor_specific) -> dict[int, dict]:
    try:
        data = bytes(int(value) & 0xFF for value in (vendor_specific or []))
    except Exception:
        return {}
    attributes = {}
    if len(data) < 14:
        return attributes
    for offset in range(2, min(len(data), 362), 12):
        attr_id = data[offset]
        if attr_id in (0, 0xFF) or offset + 12 > len(data):
            continue
        raw_bytes = list(data[offset + 5:offset + 11])
        attributes[attr_id] = {
            "id": attr_id,
            "flags": int.from_bytes(data[offset + 1:offset + 3], "little"),
            "current": int(data[offset + 3]),
            "worst": int(data[offset + 4]),
            "raw_bytes": raw_bytes,
            "raw": _smart_raw_value(raw_bytes),
        }
    return attributes


def _normalize_disk_interface(interface: str, model: str = "", media_type: str = "") -> str:
    raw = str(interface or "").strip()
    upper = raw.upper()
    combo = f"{raw} {model or ''} {media_type or ''}".upper()
    if "NVME" in combo or "NVM EXPRESS" in combo:
        return "NVMe"
    if any(token in combo for token in ("SATA", "SERIAL ATA", "AHCI")):
        return "SATA"
    if upper == "ATA":
        return "SATA"
    if "USB" in combo:
        return "USB"
    if "SAS" in combo:
        return "SAS"
    if "SCSI" in combo:
        return "SCSI"
    if "RAID" in combo:
        return "RAID"
    return raw or "Bilinmiyor"


def _looks_like_ssd(model: str, media_type: str, interface: str, attributes: dict[int, dict] | None = None) -> bool:
    haystack = f"{model or ''} {media_type or ''} {interface or ''}".casefold()
    if any(token in haystack for token in (
        "ssd", "solid state", "solid-state", "nvme", "m.2", "msata", "pcie", "2280"
    )):
        return True
    if any(token in haystack for token in ("hdd", "hard disk", "mechanical", "spinning")):
        return False
    attrs = attributes or {}
    ssd_life_attrs = {0xA9, 0xAD, 0xB1, 0xCA, 0xD1, 0xE7, 0xE8, 0xE9}
    if any(attr in attrs for attr in ssd_life_attrs):
        return True
    return _normalize_disk_interface(interface, model, media_type) == "NVMe"


def _ata_life_remaining(model: str, attributes: dict[int, dict], interface: str = "SATA") -> tuple[int | None, str]:
    """Read only vendor-defined SSD life fields; never invent a percentage."""
    model_upper = str(model or "").upper().strip()
    source_prefix = "SATA SMART" if _normalize_disk_interface(interface, model, "") == "SATA" else "ATA SMART"

    def current(attr_id: int):
        item = attributes.get(attr_id)
        value = item.get("current") if item else None
        return int(value) if isinstance(value, int) and 0 <= value <= 100 else None

    def raw_byte(attr_id: int, index: int = 0):
        item = attributes.get(attr_id)
        values = item.get("raw_bytes") if item else None
        if not values or index >= len(values):
            return None
        value = int(values[index])
        return value if 0 <= value <= 100 else None

    def normalized_remaining(attr_id: int, label: str):
        value = current(attr_id)
        if value is not None:
            return value, f"{source_prefix} {attr_id:02X} — {label}"
        return None

    def raw_remaining(attr_id: int, label: str):
        value = raw_byte(attr_id)
        if value is not None:
            return value, f"{source_prefix} {attr_id:02X} — {label}"
        return None

    # WD Green / WD Blue / SanDisk SATA SSD:
    # SMART 169 (0xA9) is Remaining Lifetime Percentage. 100 -> 0.
    # WDC WDS240G2G0A-00JH30 must be read from this field.
    is_wd_sandisk = (
        model_upper.startswith("WDC ")
        or model_upper.startswith("WD ")
        or "WESTERN DIGITAL" in model_upper
        or "SANDISK" in model_upper
        or "WDS" in model_upper
    )
    if is_wd_sandisk:
        result = normalized_remaining(0xA9, "Kalan ömür yüzdesi")
        if result:
            return result
        # A few SanDisk firmwares expose the same percentage in raw byte 0.
        result = raw_remaining(0xA9, "Kalan ömür yüzdesi")
        if result:
            return result
        return None, ""

    # Micron / Crucial: SMART 202 (0xCA) raw byte 0 is lifetime USED.
    if any(name in model_upper for name in ("MICRON", "CRUCIAL")):
        used = raw_byte(0xCA)
        if used is not None:
            return max(0, min(100, 100 - used)), f"{source_prefix} CA — Kullanılan ömür"
        return None, ""

    # Samsung SATA SSDs: SMART 177 (0xB1), normalized value is life remaining.
    if "SAMSUNG" in model_upper:
        result = normalized_remaining(0xB1, "Wear Leveling / kalan ömür")
        return result if result else (None, "")

    # Kingston SATA SSDs: SMART 231 (0xE7) is SSD Life Left.
    if "KINGSTON" in model_upper:
        result = raw_remaining(0xE7, "SSD Life Left")
        if result:
            return result
        result = normalized_remaining(0xE7, "SSD Life Left")
        return result if result else (None, "")

    # Intel SATA SSDs: SMART 233 (0xE9) Media Wearout Indicator.
    if "INTEL" in model_upper:
        result = normalized_remaining(0xE9, "Media Wearout Indicator")
        return result if result else (None, "")

    # Toshiba / Kioxia SATA SSDs commonly expose life left in 0xE7.
    if any(name in model_upper for name in ("KIOXIA", "TOSHIBA")):
        result = normalized_remaining(0xE7, "SSD Life Left")
        if result:
            return result
        result = raw_remaining(0xE7, "SSD Life Left")
        return result if result else (None, "")

    # Phison-based consumer SATA SSDs commonly use 0xE7 as SSD Life Left.
    if any(name in model_upper for name in (
        "ADATA", "TEAMGROUP", "TEAM ", "CORSAIR", "PNY", "SILICON POWER",
        "HIKSEMI", "HIKVISION", "PATRIOT", "GIGABYTE SSD"
    )):
        result = normalized_remaining(0xE7, "SSD Life Left")
        if result:
            return result
        result = raw_remaining(0xE7, "SSD Life Left")
        return result if result else (None, "")

    # OCZ / Indilinx commonly use 0xD1 for SSD life left.
    if any(name in model_upper for name in ("OCZ", "INDILINX")):
        result = normalized_remaining(0xD1, "SSD Life Left")
        return result if result else (None, "")

    # Unknown vendor: do not guess from E7/E8/E9/B1 because meanings differ.
    return None, ""


def rich_system_info(base: dict | None = None) -> dict:
    """Read detailed hardware and genuine SMART/NVMe health data."""
    fallback = _complete_hardware_fallback(base or core.hardware_info())
    script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$os = Get-CimInstance Win32_OperatingSystem | Select-Object BuildNumber, Caption
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1 Name
$board = Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer, Product, Version
$bios = Get-CimInstance Win32_BIOS | Select-Object SMBIOSBIOSVersion, Manufacturer, ReleaseDate
$gpus = @(Get-CimInstance Win32_VideoController | Select-Object Name, AdapterCompatibility, PNPDeviceID)
$memory = @(Get-CimInstance Win32_PhysicalMemory | Select-Object Manufacturer, PartNumber, Capacity, ConfiguredClockSpeed, Speed)
$disks = @(Get-CimInstance Win32_DiskDrive | Select-Object Model, Size, InterfaceType, MediaType, Status, SerialNumber, Index, FirmwareRevision, Partitions, BytesPerSector, PNPDeviceID)
try {
    $storageDisks = @(Get-Disk | Select-Object Number, FriendlyName, SerialNumber, BusType, PartitionStyle, OperationalStatus, HealthStatus, Size, IsBoot, IsSystem, IsReadOnly, IsOffline)
} catch { $storageDisks = @() }
try {
    $physicalDisks = @(Get-PhysicalDisk | ForEach-Object {
        $pd = $_
        $rel = $null
        try { $rel = Get-StorageReliabilityCounter -PhysicalDisk $pd -ErrorAction SilentlyContinue } catch {}
        [PSCustomObject]@{
            FriendlyName = $pd.FriendlyName; Model = $pd.Model; SerialNumber = $pd.SerialNumber
            DeviceId = $pd.DeviceId; BusType = $pd.BusType; MediaType = $pd.MediaType
            HealthStatus = $pd.HealthStatus; OperationalStatus = ($pd.OperationalStatus -join ', '); Size = $pd.Size
            Wear = if ($rel) { $rel.Wear } else { $null }
            Temperature = if ($rel) { $rel.Temperature } else { $null }
            TemperatureMax = if ($rel) { $rel.TemperatureMax } else { $null }
            PowerOnHours = if ($rel) { $rel.PowerOnHours } else { $null }
            ReadErrorsTotal = if ($rel) { $rel.ReadErrorsTotal } else { $null }
            ReadErrorsUncorrected = if ($rel) { $rel.ReadErrorsUncorrected } else { $null }
            WriteErrorsTotal = if ($rel) { $rel.WriteErrorsTotal } else { $null }
            WriteErrorsUncorrected = if ($rel) { $rel.WriteErrorsUncorrected } else { $null }
        }
    })
} catch { $physicalDisks = @() }
try {
    $smartData = @(Get-CimInstance -Namespace root/wmi -ClassName MSStorageDriver_FailurePredictData | ForEach-Object {
        [PSCustomObject]@{ InstanceName = $_.InstanceName; VendorSpecific = @($_.VendorSpecific) }
    })
} catch { $smartData = @() }
try {
    $smartStatus = @(Get-CimInstance -Namespace root/wmi -ClassName MSStorageDriver_FailurePredictStatus | Select-Object InstanceName, PredictFailure, Reason)
} catch { $smartStatus = @() }
[PSCustomObject]@{
    OS = $os; CPU = $cpu; Board = $board; BIOS = $bios; GPUs = $gpus; Memory = $memory; Disks = $disks
    StorageDisks = $storageDisks; PhysicalDisks = $physicalDisks; SmartData = $smartData; SmartStatus = $smartStatus
} | ConvertTo-Json -Depth 9 -Compress
"""
    raw = run_powershell_json(script, timeout=22)
    if raw is None:
        fallback["DiskProbeComplete"] = True
        fallback["DiskProbeError"] = "Windows SMART sorgusu yanıt vermedi."
        return fallback

    try:
        if not isinstance(raw, dict):
            fallback["DiskProbeComplete"] = True
            fallback["DiskProbeError"] = "Windows SMART yanıtı çözümlenemedi."
            return fallback

        def ensure_list(value):
            if not value:
                return []
            return value if isinstance(value, list) else [value]

        def as_dict(value):
            return value if isinstance(value, dict) else {}

        def parse_int(value):
            if value is None or value == "":
                return None
            try:
                return int(value)
            except (TypeError, ValueError):
                try:
                    return int(float(value))
                except (TypeError, ValueError):
                    return None

        def clean_id(value):
            return re.sub(r"[^a-z0-9]", "", str(value or "").casefold())

        def format_number(value):
            if value is None:
                return "—"
            try:
                return f"{int(value):,}".replace(",", ".")
            except Exception:
                return str(value)

        def status_text(value):
            raw_status = str(value or "").strip()
            low = raw_status.casefold()
            if any(word in low for word in ("healthy", "ok")):
                return "Sağlıklı"
            if any(word in low for word in ("warning", "pred fail", "degraded", "stressed")):
                return "Uyarı"
            if any(word in low for word in ("unhealthy", "bad", "error", "lost communication")):
                return "Sorunlu"
            return raw_status or "Bilinmiyor"

        def best_match(disk, candidates):
            serial = clean_id(disk.get("SerialNumber"))
            model = clean_id(disk.get("Model"))
            index = parse_int(disk.get("Index"))
            best = None
            best_score = -1
            for candidate in candidates:
                score = 0
                candidate_serial = clean_id(candidate.get("SerialNumber"))
                candidate_name = clean_id(candidate.get("FriendlyName") or candidate.get("Model"))
                candidate_number = parse_int(candidate.get("Number") if "Number" in candidate else candidate.get("DeviceId"))
                if serial and candidate_serial and serial == candidate_serial:
                    score += 100
                elif serial and candidate_serial and (serial in candidate_serial or candidate_serial in serial):
                    score += 70
                if model and candidate_name and (model in candidate_name or candidate_name in model):
                    score += 50
                if index is not None and candidate_number is not None and index == candidate_number:
                    score += 25
                if score > best_score:
                    best = candidate
                    best_score = score
            return best if best_score > 0 else None

        def best_smart_match(disk, candidates):
            pnp = clean_id(disk.get("PNPDeviceID"))
            model = clean_id(disk.get("Model"))
            best = None
            best_score = -1
            for candidate in candidates:
                instance = clean_id(candidate.get("InstanceName"))
                score = 0
                if pnp and instance:
                    if pnp in instance or instance in pnp:
                        score += 120
                    pnp_tokens = set(re.findall(r"[a-z0-9]{4,}", str(disk.get("PNPDeviceID") or "").casefold()))
                    inst_raw = str(candidate.get("InstanceName") or "").casefold()
                    score += sum(min(len(token), 15) for token in pnp_tokens if token in inst_raw)
                if model and instance:
                    for token in re.findall(r"[a-z0-9]{4,}", model):
                        if token in instance:
                            score += min(len(token), 15)
                if score > best_score:
                    best = candidate
                    best_score = score
            return best if best_score >= 8 else None

        os_info = as_dict(raw.get("OS"))
        cpu_info = as_dict(raw.get("CPU"))
        board_info = as_dict(raw.get("Board"))
        gpus = [item for item in ensure_list(raw.get("GPUs")) if isinstance(item, dict)]
        memory = [item for item in ensure_list(raw.get("Memory")) if isinstance(item, dict)]
        disks = [item for item in ensure_list(raw.get("Disks")) if isinstance(item, dict)]
        storage_disks = [item for item in ensure_list(raw.get("StorageDisks")) if isinstance(item, dict)]
        physical_disks = [item for item in ensure_list(raw.get("PhysicalDisks")) if isinstance(item, dict)]
        smart_data = [item for item in ensure_list(raw.get("SmartData")) if isinstance(item, dict)]
        smart_status = [item for item in ensure_list(raw.get("SmartStatus")) if isinstance(item, dict)]

        ram_total = 0
        ram_brands = []
        module_summaries = []
        for item in memory:
            manu = str(item.get("Manufacturer") or "Bilinmiyor").strip()
            part = str(item.get("PartNumber") or "").strip()
            cap = parse_int(item.get("Capacity")) or 0
            ram_total += cap
            if manu and manu.casefold() != "bilinmiyor" and manu not in ram_brands:
                ram_brands.append(manu)
            gb = f"{cap / (1024**3):.0f} GB" if cap else "? GB"
            configured = str(item.get("ConfiguredClockSpeed") or item.get("Speed") or "").strip()
            bits = [gb]
            if manu and manu.casefold() != "bilinmiyor": bits.append(manu)
            if part and part.casefold() != "bilinmiyor": bits.append(part)
            if configured: bits.append(f"{configured} MHz")
            module_summaries.append(" • ".join(bits))
        ram_gb = round(ram_total / (1024**3), 1) if ram_total else 0
        ram_text = fallback["RAMText"]
        if memory:
            ram_text = f"{ram_gb:.0f} GB • {len(memory)} modül" if ram_total else f"{len(memory)} modül"
            if ram_brands: ram_text += " • " + ", ".join(ram_brands)

        gpu_descriptions = []
        gpu_vendor_keys = []
        for item in gpus:
            name = str(item.get("Name") or "Bilinmeyen GPU").strip()
            compat = str(item.get("AdapterCompatibility") or "").strip()
            pnp = str(item.get("PNPDeviceID") or "").strip()
            partner = _extract_pci_subsys_vendor(pnp)
            vendor = _normalise_vendor(f"{compat} {name} {pnp}")
            upper_pnp = pnp.upper()
            if vendor == "unknown":
                if "VEN_10DE" in upper_pnp: vendor = "nvidia"
                elif "VEN_8086" in upper_pnp: vendor = "intel"
                elif "VEN_1002" in upper_pnp or "VEN_1022" in upper_pnp: vendor = "amd"
            if vendor in GPU_DRIVER_URLS and vendor not in gpu_vendor_keys:
                gpu_vendor_keys.append(vendor)
            desc = name
            if partner and partner.casefold() not in desc.casefold(): desc = f"{partner} {desc}"
            elif compat and compat.casefold() not in desc.casefold(): desc = f"{compat} {desc}"
            gpu_descriptions.append(desc)

        board_parts = [str(board_info.get("Manufacturer") or "").strip(), str(board_info.get("Product") or "").strip()]
        board_text = " ".join(part for part in board_parts if part) or fallback["Board"]
        board_ver = str(board_info.get("Version") or "").strip()
        if board_ver and board_ver.casefold() not in ("none", "default string", "to be filled by o.e.m."):
            board_text += f" ({board_ver})"

        bios_info = as_dict(raw.get("BIOS"))
        bios_version = str(bios_info.get("SMBIOSBIOSVersion") or "").strip()
        bios_maker = str(bios_info.get("Manufacturer") or "").strip()
        bios_text = " • ".join(p for p in (bios_maker, bios_version) if p) or fallback["BIOS"]

        disk_details = []
        compact_lines = []
        for disk in disks:
            model = str(disk.get("Model") or "Bilinmeyen Disk").strip()
            index = parse_int(disk.get("Index"))
            storage_match = best_match(disk, storage_disks)
            physical_match = best_match(disk, physical_disks)
            smart_data_match = best_smart_match(disk, smart_data)
            smart_status_match = best_smart_match(disk, smart_status)

            interface_raw = str((storage_match or {}).get("BusType") or (physical_match or {}).get("BusType") or disk.get("InterfaceType") or "Bilinmiyor").strip()
            media = str((physical_match or {}).get("MediaType") or disk.get("MediaType") or "Bilinmiyor").strip()
            interface = _normalize_disk_interface(interface_raw, model, media)
            partition_style = str((storage_match or {}).get("PartitionStyle") or "Bilinmiyor").strip()
            size = parse_int((storage_match or {}).get("Size") or (physical_match or {}).get("Size") or disk.get("Size")) or 0
            size_gb = size / (1024**3) if size else 0
            size_text = f"{size_gb:.1f} GB" if size else "Boyut bilinmiyor"
            serial = str(disk.get("SerialNumber") or (storage_match or {}).get("SerialNumber") or (physical_match or {}).get("SerialNumber") or "Bilinmiyor").strip()
            firmware = str(disk.get("FirmwareRevision") or "Bilinmiyor").strip()
            partitions = parse_int(disk.get("Partitions"))
            bytes_per_sector = parse_int(disk.get("BytesPerSector"))
            is_boot = (storage_match or {}).get("IsBoot")
            is_system = (storage_match or {}).get("IsSystem")
            is_read_only = (storage_match or {}).get("IsReadOnly")
            is_offline = (storage_match or {}).get("IsOffline")

            detail = {
                "index": index,
                "model": model,
                "capacity_gb": round(size_gb, 1) if size else None,
                "capacity_text": size_text,
                "interface": interface,
                "media_type": media,
                "partition_style": partition_style,
                "serial": serial,
                "firmware": firmware,
                "partitions": partitions,
                "bytes_per_sector": bytes_per_sector,
                "is_boot": bool(is_boot) if is_boot is not None else None,
                "is_system": bool(is_system) if is_system is not None else None,
                "is_read_only": bool(is_read_only) if is_read_only is not None else None,
                "is_offline": bool(is_offline) if is_offline is not None else None,
                "health_percent": None,
                "health_status": status_text((physical_match or {}).get("HealthStatus") or (storage_match or {}).get("HealthStatus") or disk.get("Status")),
                "health_source": "Windows disk durumu",
                "temperature": parse_int((physical_match or {}).get("Temperature")),
                "power_on_hours": parse_int((physical_match or {}).get("PowerOnHours")),
                "wear_percent": None,
                "read_errors_total": parse_int((physical_match or {}).get("ReadErrorsTotal")),
                "read_errors_uncorrected": parse_int((physical_match or {}).get("ReadErrorsUncorrected")),
                "write_errors_total": parse_int((physical_match or {}).get("WriteErrorsTotal")),
                "write_errors_uncorrected": parse_int((physical_match or {}).get("WriteErrorsUncorrected")),
            }

            # First choice: the standard NVMe SMART/Health log. This is the real
            # Percentage Used value used by NVMe firmware, not the Windows Wear guess.
            nvme = read_nvme_health_log(index) if index is not None else None
            if nvme:
                detail.update(nvme)
                if "NVME" not in detail["interface"].upper():
                    detail["interface"] = "NVMe"
                if str(detail["media_type"]).casefold() in ("bilinmiyor", "unspecified"):
                    detail["media_type"] = "SSD"
            else:
                attributes = _parse_ata_smart_attributes((smart_data_match or {}).get("VendorSpecific"))
                predict_failure = bool((smart_status_match or {}).get("PredictFailure"))
                reallocated = int((attributes.get(0x05) or {}).get("raw") or 0)
                pending = int((attributes.get(0xC5) or {}).get("raw") or 0)
                uncorrectable = int((attributes.get(0xC6) or {}).get("raw") or 0)
                detail["smart_reallocated"] = reallocated
                detail["smart_pending"] = pending
                detail["smart_uncorrectable"] = uncorrectable
                detail["smart_attributes"] = attributes
                is_ssd = _looks_like_ssd(model, media, interface, attributes)
                if attributes:
                    detail["health_source"] = "SATA SMART" if detail.get("interface") == "SATA" else "ATA SMART"
                    temp_attr = attributes.get(0xC2) or attributes.get(0xBE)
                    if detail["temperature"] is None and temp_attr:
                        raw_temp = int((temp_attr.get("raw_bytes") or [0])[0])
                        if 1 <= raw_temp <= 120:
                            detail["temperature"] = raw_temp
                    if detail["power_on_hours"] is None and attributes.get(0x09):
                        detail["power_on_hours"] = int(attributes[0x09].get("raw") or 0)
                    if attributes.get(0x0C):
                        detail["power_cycles"] = int(attributes[0x0C].get("raw") or 0)
                    if is_ssd:
                        remaining, source = _ata_life_remaining(model, attributes, detail.get("interface") or interface)
                        if remaining is not None:
                            detail["health_percent"] = remaining
                            detail["wear_percent"] = max(0, 100 - remaining)
                            detail["health_source"] = source
                if predict_failure:
                    detail["health_status"] = "Sorunlu"
                elif reallocated or pending or uncorrectable:
                    detail["health_status"] = "Uyarı"
                elif attributes:
                    detail["health_status"] = "Sağlıklı"

                # Windows reliability Wear may be useful only when it is a real,
                # non-zero value. Wear=0 is not treated as proof of 100% health.
                reliability_wear = parse_int((physical_match or {}).get("Wear"))
                # Windows Wear is used only when the drive exposes no ATA SMART table.
                # If SMART attributes exist but no vendor-defined lifetime field is known,
                # showing a guessed percentage would be misleading.
                if (not attributes and detail["health_percent"] is None
                        and reliability_wear is not None and 1 <= reliability_wear <= 100):
                    detail["wear_percent"] = reliability_wear
                    detail["health_percent"] = max(0, 100 - reliability_wear)
                    detail["health_source"] = "Windows Storage Reliability / Wear"

            health_percent = detail.get("health_percent")
            if health_percent is not None:
                if detail.get("health_status") == "Sağlıklı" and int(health_percent) <= 10:
                    detail["health_status"] = "Uyarı"
                health_summary = f"%{int(health_percent)}"
            else:
                health_summary = "Gerçek yüzde desteklenmiyor"

            compact_lines.append(
                f"Disk {index if index is not None else '?'} • {model} • {size_text} • "
                f"{health_summary} • {detail['health_status']} • Kaynak: {detail['health_source']}"
            )
            detail["summary_lines"] = [
                f"Model: {model}",
                f"Kapasite: {size_text}",
                f"Bağlantı / tür: {detail['interface']} • {detail['media_type']}",
                f"Sağlık: {health_summary} • {detail['health_status']}",
                f"Sağlık kaynağı: {detail['health_source']}",
                f"Sıcaklık: {detail.get('temperature')}°C" if detail.get("temperature") is not None else "Sıcaklık: Desteklenmiyor",
                f"Çalışma süresi: {format_number(detail.get('power_on_hours'))} saat",
                f"Açılma sayısı: {format_number(detail.get('power_cycles'))}",
                f"Aşınma / kullanılan ömür: %{detail.get('wear_percent')}" if detail.get("wear_percent") is not None else "Aşınma: Desteklenmiyor",
                f"Toplam okuma: {detail.get('data_read_tb')} TB" if detail.get("data_read_tb") is not None else "Toplam okuma: Desteklenmiyor",
                f"Toplam yazma: {detail.get('data_written_tb')} TB" if detail.get("data_written_tb") is not None else "Toplam yazma: Desteklenmiyor",
                f"Güvensiz kapanma: {format_number(detail.get('unsafe_shutdowns'))}",
                f"Medya / veri bütünlüğü hatası: {format_number(detail.get('media_errors'))}",
                f"Hata günlüğü girdisi: {format_number(detail.get('error_log_entries'))}",
                f"SMART 05 yeniden eşlenen sektör: {format_number(detail.get('smart_reallocated'))}",
                f"SMART C5 bekleyen sektör: {format_number(detail.get('smart_pending'))}",
                f"SMART C6 düzeltilemeyen sektör: {format_number(detail.get('smart_uncorrectable'))}",
                f"Firmware: {firmware}",
                f"Seri no: {serial}",
                f"Bölüm stili: {partition_style}",
                f"Fiziksel disk: {index if index is not None else '?'} • Bölüm sayısı: {partitions if partitions is not None else '—'} • Sektör: {bytes_per_sector if bytes_per_sector is not None else '—'} bayt",
                f"Sistem / önyükleme: {'Evet' if detail.get('is_system') else 'Hayır'} / {'Evet' if detail.get('is_boot') else 'Hayır'}",
            ]
            disk_details.append(detail)

        return {
            "Build": str(os_info.get("BuildNumber") or fallback["Build"]),
            "WindowsCaption": str(os_info.get("Caption") or fallback["WindowsCaption"]),
            "CPU": str(cpu_info.get("Name") or fallback["CPU"]),
            "GPU": ", ".join(gpu_descriptions) if gpu_descriptions else fallback["GPU"],
            "GPUVendors": gpu_vendor_keys or fallback["GPUVendors"],
            "RAM": ram_gb or fallback["RAM"],
            "Modules": len(memory) or fallback["Modules"],
            "RAMText": ram_text,
            "RAMModulesText": "\n".join(module_summaries) if module_summaries else fallback["RAMModulesText"],
            "Board": board_text,
            "BIOS": bios_text,
            "DiskText": "\n".join(compact_lines) if compact_lines else fallback["DiskText"],
            "DisksDetailed": disk_details,
            "DiskProbeComplete": True,
        }
    except Exception as exc:
        core.log_line(f"Gelişmiş sistem / SMART özeti okunamadı, temel bilgi kullanılıyor: {exc}")
        fallback["DiskProbeComplete"] = True
        fallback["DiskProbeError"] = str(exc)
        return fallback


# ---------------------------------------------------------------------------
# NVIDIA global performance profile support
# ---------------------------------------------------------------------------
NVIDIA_STATE_DIR = Path(
    os.environ.get("ProgramData", str(Path.home()))
) / "TBooster" / "NVIDIA"
NVIDIA_TOOL_DIR = NVIDIA_STATE_DIR / "ProfileInspector"
NVIDIA_BACKUP_FILE = NVIDIA_STATE_DIR / "TB_NVIDIA_OLD_PROFILES.nip"
NVIDIA_STATE_FILE = NVIDIA_STATE_DIR / "state.json"
NVIDIA_PERFORMANCE_FILE = NVIDIA_STATE_DIR / "TB_NVIDIA_MAX_PERFORMANCE.nip"

NVIDIA_PROFILE_INSPECTOR_REPO = "Orbmu2k/nvidiaProfileInspector"
NVIDIA_PROFILE_INSPECTOR_API = (
    "https://api.github.com/repos/"
    + NVIDIA_PROFILE_INSPECTOR_REPO
    + "/releases?per_page=20"
)

NVIDIA_PERFORMANCE_PROFILE_XML = '''<?xml version="1.0" encoding="utf-16"?>
<ArrayOfProfile>
  <Profile>
    <ProfileName>Base Profile</ProfileName>
    <Executeables />
    <Settings>
      <ProfileSetting>
        <SettingNameInfo>Preferred refresh rate</SettingNameInfo>
        <SettingID>6600001</SettingID>
        <SettingValue>1</SettingValue>
        <ValueType>Dword</ValueType>
      </ProfileSetting>
      <ProfileSetting>
        <SettingNameInfo>Vertical Sync</SettingNameInfo>
        <SettingID>11041231</SettingID>
        <SettingValue>138504007</SettingValue>
        <ValueType>Dword</ValueType>
      </ProfileSetting>
      <ProfileSetting>
        <SettingNameInfo>Power management mode</SettingNameInfo>
        <SettingID>274197361</SettingID>
        <SettingValue>1</SettingValue>
        <ValueType>Dword</ValueType>
      </ProfileSetting>
      <ProfileSetting>
        <SettingNameInfo>Toggle the VRR global feature</SettingNameInfo>
        <SettingID>278196567</SettingID>
        <SettingValue>0</SettingValue>
        <ValueType>Dword</ValueType>
      </ProfileSetting>
      <ProfileSetting>
        <SettingNameInfo>VRR requested state</SettingNameInfo>
        <SettingID>278196727</SettingID>
        <SettingValue>0</SettingValue>
        <ValueType>Dword</ValueType>
      </ProfileSetting>
      <ProfileSetting>
        <SettingNameInfo>Variable refresh Rate</SettingNameInfo>
        <SettingID>279476686</SettingID>
        <SettingValue>0</SettingValue>
        <ValueType>Dword</ValueType>
      </ProfileSetting>
      <ProfileSetting>
        <SettingNameInfo>Enable G-SYNC globally</SettingNameInfo>
        <SettingID>294973784</SettingID>
        <SettingValue>0</SettingValue>
        <ValueType>Dword</ValueType>
      </ProfileSetting>
      <ProfileSetting>
        <SettingNameInfo>Triple buffering</SettingNameInfo>
        <SettingID>553505273</SettingID>
        <SettingValue>0</SettingValue>
        <ValueType>Dword</ValueType>
      </ProfileSetting>
    </Settings>
  </Profile>
</ArrayOfProfile>
'''


def _nvidia_subprocess(args, cwd=None, timeout=180):
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(
        [str(item) for item in args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        creationflags=creationflags,
    )


def _load_nvidia_state() -> dict:
    try:
        if NVIDIA_STATE_FILE.exists():
            data = json.loads(NVIDIA_STATE_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except Exception as exc:
        core.log_line(f"NVIDIA durum dosyası okunamadı: {exc}")
    return {}


def _save_nvidia_state(data: dict) -> None:
    NVIDIA_STATE_DIR.mkdir(parents=True, exist_ok=True)
    NVIDIA_STATE_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def nvidia_profile_active() -> bool:
    data = _load_nvidia_state()
    return bool(data.get("active") and NVIDIA_BACKUP_FILE.exists())


def find_nvidia_profile_inspector() -> Path | None:
    candidates = [
        APP_DIR / "nvidiaProfileInspector.exe",
        APP_DIR / "nvidiaProfileInspector" / "nvidiaProfileInspector.exe",
        NVIDIA_TOOL_DIR / "nvidiaProfileInspector.exe",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate

    if NVIDIA_TOOL_DIR.exists():
        for candidate in NVIDIA_TOOL_DIR.rglob("nvidiaProfileInspector.exe"):
            if candidate.is_file():
                return candidate
    return None


def download_official_nvidia_profile_inspector(callback) -> Path:
    NVIDIA_TOOL_DIR.mkdir(parents=True, exist_ok=True)
    callback("NVIDIA Profile Inspector resmî GitHub sürümü indiriliyor…")

    zip_path = NVIDIA_STATE_DIR / "nvidiaProfileInspector_latest.zip"
    extract_path = NVIDIA_TOOL_DIR
    zip_ps = str(zip_path).replace("'", "''")
    extract_ps = str(extract_path).replace("'", "''")
    ps_script = f'''\n$ErrorActionPreference = 'Stop'\n$headers = @{{ 'User-Agent' = 'T-Booster' }}\n$releases = Invoke-RestMethod -Headers $headers -Uri '{NVIDIA_PROFILE_INSPECTOR_API}'
$release = $releases | Where-Object {{ -not $_.draft -and $_.tag_name -match '^v3[.]' }} | Select-Object -First 1
if ($null -eq $release) {{ throw 'Yedekleme destekli NVIDIA Profile Inspector v3 sürümü bulunamadı.' }}
$asset = $release.assets | Where-Object {{ $_.name -match '[.]zip$' }} | Select-Object -First 1
if ($null -eq $asset) {{ throw 'GitHub sürümünde ZIP varlığı bulunamadı.' }}
$url = [string]$asset.browser_download_url\nif ($url -notmatch '^https://github[.]com/Orbmu2k/nvidiaProfileInspector/releases/download/') {{ throw 'İndirme adresi resmî depo ile eşleşmedi.' }}\nInvoke-WebRequest -UseBasicParsing -Headers $headers -Uri $url -OutFile '{zip_ps}'\nif (Test-Path '{extract_ps}') {{ Get-ChildItem '{extract_ps}' -Force | Remove-Item -Recurse -Force }}\nExpand-Archive -LiteralPath '{zip_ps}' -DestinationPath '{extract_ps}' -Force\n'''
    result = _nvidia_subprocess(
        [
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            ps_script,
        ],
        timeout=240,
    )
    if result.returncode != 0:
        details = (result.stderr or result.stdout or "Bilinmeyen hata").strip()
        raise RuntimeError("NVIDIA Profile Inspector indirilemedi: " + details)

    exe = find_nvidia_profile_inspector()
    if not exe:
        raise RuntimeError("İndirme tamamlandı ancak nvidiaProfileInspector.exe bulunamadı.")

    try:
        zip_path.unlink(missing_ok=True)
    except Exception:
        pass
    callback("NVIDIA Profile Inspector hazır.")
    return exe


def ensure_nvidia_profile_inspector(callback, allow_download=True) -> Path:
    exe = find_nvidia_profile_inspector()
    if exe:
        return exe
    if not allow_download:
        raise RuntimeError("NVIDIA Profile Inspector bulunamadı.")
    return download_official_nvidia_profile_inspector(callback)


def _export_nvidia_backup(exe: Path, callback) -> Path:
    callback("Mevcut NVIDIA profil özelleştirmeleri yedekleniyor…")
    tool_dir = exe.parent
    before = {
        str(item.resolve()): item.stat().st_mtime_ns
        for item in tool_dir.rglob("*.nip")
        if item.is_file()
    }
    started_ns = time.time_ns()
    result = _nvidia_subprocess(
        [exe, "-exportCustomized"],
        cwd=tool_dir,
        timeout=120,
    )
    if result.returncode != 0:
        details = (result.stderr or result.stdout or "Bilinmeyen hata").strip()
        raise RuntimeError("NVIDIA profil yedeği alınamadı: " + details)

    candidates = []
    for item in tool_dir.rglob("*.nip"):
        if not item.is_file():
            continue
        old_stamp = before.get(str(item.resolve()))
        stamp = item.stat().st_mtime_ns
        if old_stamp is None or stamp != old_stamp or stamp >= started_ns - 3_000_000_000:
            candidates.append(item)

    named = [item for item in candidates if "customized" in item.name.casefold()]
    if named:
        candidates = named
    if not candidates:
        candidates = [
            item for item in tool_dir.rglob("*.nip")
            if item.is_file() and "customized" in item.name.casefold()
        ]
    if not candidates:
        raise RuntimeError("NVIDIA Profile Inspector yedek dosyası oluşturmadı.")

    newest = max(candidates, key=lambda item: item.stat().st_mtime_ns)
    NVIDIA_STATE_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(newest, NVIDIA_BACKUP_FILE)
    callback("NVIDIA profil yedeği güvenli klasöre kaydedildi.")
    return NVIDIA_BACKUP_FILE


def apply_nvidia_max_performance(callback, allow_download=True) -> dict:
    detected = driver_hardware_info()
    if not detected.get("ok") or "nvidia" not in (detected.get("gpu_vendors") or []):
        raise RuntimeError("Bu sistemde desteklenen NVIDIA ekran kartı algılanmadı.")

    NVIDIA_STATE_DIR.mkdir(parents=True, exist_ok=True)
    exe = ensure_nvidia_profile_inspector(callback, allow_download=allow_download)
    state = _load_nvidia_state()

    if not state.get("active") or not NVIDIA_BACKUP_FILE.exists():
        _export_nvidia_backup(exe, callback)

    NVIDIA_PERFORMANCE_FILE.write_text(
        NVIDIA_PERFORMANCE_PROFILE_XML,
        encoding="utf-16",
    )
    callback("NVIDIA maksimum performans profili uygulanıyor…")
    result = _nvidia_subprocess(
        [exe, "-silentImport", NVIDIA_PERFORMANCE_FILE],
        cwd=exe.parent,
        timeout=120,
    )
    if result.returncode != 0:
        details = (result.stderr or result.stdout or "Bilinmeyen hata").strip()
        raise RuntimeError("NVIDIA profili uygulanamadı: " + details)

    state.update(
        {
            "active": True,
            "backup": str(NVIDIA_BACKUP_FILE),
            "profile": str(NVIDIA_PERFORMANCE_FILE),
            "applied_at": dt.datetime.now().isoformat(timespec="seconds"),
            "gpu_names": detected.get("gpu_names") or [],
        }
    )
    _save_nvidia_state(state)
    callback("NVIDIA maksimum performans profili uygulandı.")
    return {
        "applied": True,
        "backup": str(NVIDIA_BACKUP_FILE),
        "gpu_names": detected.get("gpu_names") or [],
    }


def restore_nvidia_profile(callback, allow_download=True) -> dict:
    state = _load_nvidia_state()
    if not state.get("active"):
        return {"restored": False, "reason": "aktif_degil"}
    if not NVIDIA_BACKUP_FILE.exists():
        raise RuntimeError("NVIDIA geri alma yedeği bulunamadı.")

    exe = ensure_nvidia_profile_inspector(callback, allow_download=allow_download)
    callback("Eski NVIDIA profil ayarları geri yükleniyor…")
    result = _nvidia_subprocess(
        [exe, "-silentImport", NVIDIA_BACKUP_FILE],
        cwd=exe.parent,
        timeout=120,
    )
    if result.returncode != 0:
        details = (result.stderr or result.stdout or "Bilinmeyen hata").strip()
        raise RuntimeError("NVIDIA profil yedeği geri yüklenemedi: " + details)

    state["active"] = False
    state["restored_at"] = dt.datetime.now().isoformat(timespec="seconds")
    _save_nvidia_state(state)
    callback("Eski NVIDIA profil ayarları geri yüklendi.")
    return {"restored": True, "backup": str(NVIDIA_BACKUP_FILE)}


# ---------------------------------------------------------------------------
# Intel Graphics güvenli maksimum performans desteği
# ---------------------------------------------------------------------------
INTEL_STATE_DIR = Path(
    os.environ.get("ProgramData", str(Path.home()))
) / "TBooster" / "Intel"
INTEL_BACKUP_FILE = INTEL_STATE_DIR / "intel_power_backup.json"
INTEL_STATE_FILE = INTEL_STATE_DIR / "state.json"
INTEL_GRAPHICS_SUBGROUP_GUID = "44f3beca-a7e0-460e-9df2-bb8b99e0cba6"
INTEL_GRAPHICS_POWER_SETTING_GUID = "3619c3f2-afb2-4afc-b0e9-e7fef372de36"
INTEL_MAXIMUM_PERFORMANCE_INDEX = 2


class _POWER_GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _power_guid(value: str) -> _POWER_GUID:
    return _POWER_GUID.from_buffer_copy(uuid.UUID(str(value)).bytes_le)


def _power_guid_text(value: _POWER_GUID) -> str:
    raw = ctypes.string_at(ctypes.byref(value), ctypes.sizeof(value))
    return str(uuid.UUID(bytes_le=raw))


def _power_get_active_scheme_guid() -> str:
    powrprof = ctypes.WinDLL("PowrProf.dll")
    fn = powrprof.PowerGetActiveScheme
    fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.POINTER(_POWER_GUID))]
    fn.restype = wintypes.DWORD
    pointer = ctypes.POINTER(_POWER_GUID)()
    result = int(fn(None, ctypes.byref(pointer)))
    if result != 0 or not pointer:
        raise OSError(result, "Etkin güç planı okunamadı.")
    try:
        return _power_guid_text(pointer.contents)
    finally:
        try:
            ctypes.windll.kernel32.LocalFree(ctypes.cast(pointer, ctypes.c_void_p))
        except Exception:
            pass


def _power_read_value_index(
    scheme_guid: str,
    subgroup_guid: str,
    setting_guid: str,
    *,
    dc: bool = False,
) -> int | None:
    try:
        powrprof = ctypes.WinDLL("PowrProf.dll")
        function_name = "PowerReadDCValueIndex" if dc else "PowerReadACValueIndex"
        fn = getattr(powrprof, function_name)
        fn.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(_POWER_GUID),
            ctypes.POINTER(_POWER_GUID),
            ctypes.POINTER(_POWER_GUID),
            ctypes.POINTER(wintypes.DWORD),
        ]
        fn.restype = wintypes.DWORD
        scheme = _power_guid(scheme_guid)
        subgroup = _power_guid(subgroup_guid)
        setting = _power_guid(setting_guid)
        value = wintypes.DWORD()
        result = int(
            fn(
                None,
                ctypes.byref(scheme),
                ctypes.byref(subgroup),
                ctypes.byref(setting),
                ctypes.byref(value),
            )
        )
        return int(value.value) if result == 0 else None
    except Exception:
        return None


def _power_write_value_index(
    scheme_guid: str,
    subgroup_guid: str,
    setting_guid: str,
    value: int,
    *,
    dc: bool = False,
) -> bool:
    try:
        powrprof = ctypes.WinDLL("PowrProf.dll")
        function_name = "PowerWriteDCValueIndex" if dc else "PowerWriteACValueIndex"
        fn = getattr(powrprof, function_name)
        fn.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(_POWER_GUID),
            ctypes.POINTER(_POWER_GUID),
            ctypes.POINTER(_POWER_GUID),
            wintypes.DWORD,
        ]
        fn.restype = wintypes.DWORD
        scheme = _power_guid(scheme_guid)
        subgroup = _power_guid(subgroup_guid)
        setting = _power_guid(setting_guid)
        result = int(
            fn(
                None,
                ctypes.byref(scheme),
                ctypes.byref(subgroup),
                ctypes.byref(setting),
                wintypes.DWORD(int(value)),
            )
        )
        return result == 0
    except Exception:
        return False


def _power_set_active_scheme(scheme_guid: str) -> bool:
    try:
        powrprof = ctypes.WinDLL("PowrProf.dll")
        fn = powrprof.PowerSetActiveScheme
        fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(_POWER_GUID)]
        fn.restype = wintypes.DWORD
        scheme = _power_guid(scheme_guid)
        return int(fn(None, ctypes.byref(scheme))) == 0
    except Exception:
        return False


def _load_intel_state() -> dict:
    try:
        if INTEL_STATE_FILE.exists():
            data = json.loads(INTEL_STATE_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except Exception as exc:
        core.log_line(f"Intel durum dosyası okunamadı: {exc}")
    return {}


def _save_intel_state(data: dict) -> None:
    INTEL_STATE_DIR.mkdir(parents=True, exist_ok=True)
    INTEL_STATE_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def intel_performance_active() -> bool:
    state = _load_intel_state()
    return bool(state.get("active") and INTEL_BACKUP_FILE.exists())


def apply_intel_max_performance(callback) -> dict:
    detected = driver_hardware_info()
    if not detected.get("ok") or "intel" not in (detected.get("gpu_vendors") or []):
        raise RuntimeError("Bu sistemde Intel ekran kartı algılanmadı.")

    scheme_guid = _power_get_active_scheme_guid()
    old_ac = _power_read_value_index(
        scheme_guid,
        INTEL_GRAPHICS_SUBGROUP_GUID,
        INTEL_GRAPHICS_POWER_SETTING_GUID,
        dc=False,
    )
    old_dc = _power_read_value_index(
        scheme_guid,
        INTEL_GRAPHICS_SUBGROUP_GUID,
        INTEL_GRAPHICS_POWER_SETTING_GUID,
        dc=True,
    )

    if old_ac is None:
        callback(
            "Intel Graphics Power Plan bu sürücüde Windows güç API'si üzerinden sunulmuyor; "
            "güvenli Windows/GPU performans ayarları uygulandı."
        )
        return {
            "applied": False,
            "supported": False,
            "gpu_names": detected.get("gpu_names") or [],
            "reason": "intel_power_setting_not_exposed",
        }

    # Aktif bir Intel ayarı varsa ilk/orijinal yedeği koru; tekrar basıldığında
    # 2 değerini yedekleyip geri alma işlevini bozmamalı.
    if not intel_performance_active():
        INTEL_STATE_DIR.mkdir(parents=True, exist_ok=True)
        backup = {
            "scheme_guid": scheme_guid,
            "ac_index": old_ac,
            "dc_index": old_dc,
            "created_at": dt.datetime.now().isoformat(timespec="seconds"),
            "gpu_names": detected.get("gpu_names") or [],
        }
        INTEL_BACKUP_FILE.write_text(
            json.dumps(backup, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    if not _power_write_value_index(
        scheme_guid,
        INTEL_GRAPHICS_SUBGROUP_GUID,
        INTEL_GRAPHICS_POWER_SETTING_GUID,
        INTEL_MAXIMUM_PERFORMANCE_INDEX,
        dc=False,
    ):
        raise RuntimeError("Intel Graphics Power Plan maksimum performansa alınamadı.")

    _power_set_active_scheme(scheme_guid)
    verify_ac = _power_read_value_index(
        scheme_guid,
        INTEL_GRAPHICS_SUBGROUP_GUID,
        INTEL_GRAPHICS_POWER_SETTING_GUID,
        dc=False,
    )
    if verify_ac != INTEL_MAXIMUM_PERFORMANCE_INDEX:
        raise RuntimeError("Intel maksimum performans değeri doğrulanamadı.")

    state = _load_intel_state()
    state.update(
        {
            "active": True,
            "backup": str(INTEL_BACKUP_FILE),
            "scheme_guid": scheme_guid,
            "applied_at": dt.datetime.now().isoformat(timespec="seconds"),
            "gpu_names": detected.get("gpu_names") or [],
        }
    )
    _save_intel_state(state)
    callback(
        "Intel Graphics Power Plan (prize takılı): Maximum Performance. "
        "Batarya profili korunmuştur."
    )
    return {
        "applied": True,
        "supported": True,
        "backup": str(INTEL_BACKUP_FILE),
        "old_ac": old_ac,
        "new_ac": INTEL_MAXIMUM_PERFORMANCE_INDEX,
        "dc_preserved": old_dc,
        "gpu_names": detected.get("gpu_names") or [],
    }


def restore_intel_performance(callback) -> dict:
    state = _load_intel_state()
    if not state.get("active"):
        return {"restored": False, "reason": "aktif_degil"}
    if not INTEL_BACKUP_FILE.exists():
        raise RuntimeError("Intel geri alma yedeği bulunamadı.")

    backup = json.loads(INTEL_BACKUP_FILE.read_text(encoding="utf-8"))
    scheme_guid = str(backup.get("scheme_guid") or "").strip()
    if not scheme_guid:
        raise RuntimeError("Intel yedeğinde güç planı kimliği yok.")

    callback("Eski Intel grafik güç ayarı geri yükleniyor…")
    restored_any = False
    old_ac = backup.get("ac_index")
    old_dc = backup.get("dc_index")
    if old_ac is not None:
        restored_any = _power_write_value_index(
            scheme_guid,
            INTEL_GRAPHICS_SUBGROUP_GUID,
            INTEL_GRAPHICS_POWER_SETTING_GUID,
            int(old_ac),
            dc=False,
        ) or restored_any
    if old_dc is not None:
        restored_any = _power_write_value_index(
            scheme_guid,
            INTEL_GRAPHICS_SUBGROUP_GUID,
            INTEL_GRAPHICS_POWER_SETTING_GUID,
            int(old_dc),
            dc=True,
        ) or restored_any
    if not restored_any:
        raise RuntimeError("Intel grafik güç ayarı geri yüklenemedi.")

    try:
        current_scheme = _power_get_active_scheme_guid()
    except Exception:
        current_scheme = ""
    if current_scheme.casefold() == scheme_guid.casefold():
        _power_set_active_scheme(scheme_guid)
    state["active"] = False
    state["restored_at"] = dt.datetime.now().isoformat(timespec="seconds")
    _save_intel_state(state)
    callback("Eski Intel grafik güç ayarı geri yüklendi.")
    return {"restored": True, "backup": str(INTEL_BACKUP_FILE)}


EXTRA_OPTION_GROUPS = {
    "game_mode": [
        ("v4_game_mode_1", "HKCU", r"Software\Microsoft\GameBar", "AllowAutoGameMode", core.REG_DWORD, 1),
        ("v4_game_mode_2", "HKCU", r"Software\Microsoft\GameBar", "AutoGameModeEnabled", core.REG_DWORD, 1),
    ],
    "game_dvr_off": [
        ("v4_dvr_1", "HKCU", r"System\GameConfigStore", "GameDVR_Enabled", core.REG_DWORD, 0),
        ("v4_dvr_2", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", core.REG_DWORD, 0),
    ],
    "hags": [("v4_hags", "HKLM", r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode", core.REG_DWORD, 2)],
    "mouse_accel_off": [
        ("v4_mouse_1", "HKCU", r"Control Panel\Mouse", "MouseSpeed", core.REG_SZ, "0"),
        ("v4_mouse_2", "HKCU", r"Control Panel\Mouse", "MouseThreshold1", core.REG_SZ, "0"),
        ("v4_mouse_3", "HKCU", r"Control Panel\Mouse", "MouseThreshold2", core.REG_SZ, "0"),
    ],
    "focus_assist_off": [
        ("v4_focus_1", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\QuietHours", "QuietHoursActive", core.REG_DWORD, 0),
        ("v4_focus_2", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings", "NOC_GLOBAL_SETTING_TOASTS_ENABLED", core.REG_DWORD, 1),
    ],
    "power_throttle_off": [("v4_power_throttle", "HKLM", r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling", "PowerThrottlingOff", core.REG_DWORD, 1)],
    "mpo_off": [("v4_mpo", "HKLM", r"SOFTWARE\Microsoft\Windows\Dwm", "OverlayTestMode", core.REG_DWORD, 5)],
    "fullscreen_opt_off": [
        ("v4_fso_1", "HKCU", r"System\GameConfigStore", "GameDVR_FSEBehaviorMode", core.REG_DWORD, 2),
        ("v4_fso_2", "HKCU", r"System\GameConfigStore", "GameDVR_HonorUserFSEBehaviorMode", core.REG_DWORD, 1),
    ],
    "dark_theme": [
        ("v4_theme_1", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme", core.REG_DWORD, 0),
        ("v4_theme_2", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "SystemUsesLightTheme", core.REG_DWORD, 0),
    ],
    "long_paths": [("v4_long_paths", "HKLM", r"SYSTEM\CurrentControlSet\Control\FileSystem", "LongPathsEnabled", core.REG_DWORD, 1)],
    "file_extensions": [("v4_extensions", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "HideFileExt", core.REG_DWORD, 0)],
    "hidden_files": [
        ("v4_hidden_1", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "Hidden", core.REG_DWORD, 1),
        ("v4_hidden_2", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "ShowSuperHidden", core.REG_DWORD, 1),
    ],
    "lock_screen_off": [("v4_lock_screen", "HKLM", r"SOFTWARE\Policies\Microsoft\Windows\Personalization", "NoLockScreen", core.REG_DWORD, 1)],
    "bing_search_off": [
        ("v4_bing_1", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Search", "BingSearchEnabled", core.REG_DWORD, 0),
        ("v4_bing_2", "HKCU", r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions", core.REG_DWORD, 1),
    ],
    "recommendations_off": [("v4_recommendations", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "Start_IrisRecommendations", core.REG_DWORD, 0)],
    "taskbar_search_icon": [("v4_search_icon", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Search", "SearchboxTaskbarMode", core.REG_DWORD, 1)],
    "taskview_off": [("v4_taskview", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "ShowTaskViewButton", core.REG_DWORD, 0)],
    "numlock_on": [("v4_numlock", "HKCU", r"Control Panel\Keyboard", "InitialKeyboardIndicators", core.REG_SZ, "2")],
    "sticky_keys_off": [
        ("v4_sticky", "HKCU", r"Control Panel\Accessibility\StickyKeys", "Flags", core.REG_SZ, "506"),
        ("v4_filter", "HKCU", r"Control Panel\Accessibility\Keyboard Response", "Flags", core.REG_SZ, "122"),
        ("v4_toggle", "HKCU", r"Control Panel\Accessibility\ToggleKeys", "Flags", core.REG_SZ, "58"),
    ],
    "taskbar_badges_off": [("v4_badges", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "TaskbarBadges", core.REG_DWORD, 0)],
    "aero_shake_off": [("v4_shake", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "DisallowShaking", core.REG_DWORD, 1)],
    "app_tracking_off": [("v4_tracking", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "Start_TrackProgs", core.REG_DWORD, 0)],
    "sync_ads_off": [("v4_sync_ads", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "ShowSyncProviderNotifications", core.REG_DWORD, 0)],
    "transparency_off": [("v4_transparency", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "EnableTransparency", core.REG_DWORD, 0)],
    "widgets_off": [("v4_widgets", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "TaskbarDa", core.REG_DWORD, 0)],
    "copilot_off": [("v4_copilot", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "ShowCopilotButton", core.REG_DWORD, 0)],
    "end_task_menu": [("v4_end_task", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced\TaskbarDeveloperSettings", "TaskbarEndTask", core.REG_DWORD, 1)],
    "logon_blur_off": [("v44_logon_blur", "HKLM", r"SOFTWARE\Policies\Microsoft\Windows\System", "DisableAcrylicBackgroundOnLogon", core.REG_DWORD, 1)],
    "windows_spotlight_off": [
        ("v44_spotlight_1", "HKCU", r"Software\Policies\Microsoft\Windows\CloudContent", "DisableWindowsSpotlightFeatures", core.REG_DWORD, 1),
        ("v44_spotlight_2", "HKCU", r"Software\Policies\Microsoft\Windows\CloudContent", "DisableSpotlightCollectionOnDesktop", core.REG_DWORD, 1),
    ],
    "lock_notifications_off": [("v44_lock_notify", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings", "NOC_GLOBAL_SETTING_ALLOW_TOASTS_ABOVE_LOCK", core.REG_DWORD, 0)],
    "lock_camera_off": [("v44_lock_camera", "HKLM", r"SOFTWARE\Policies\Microsoft\Windows\Personalization", "NoLockScreenCamera", core.REG_DWORD, 1)],
    "tray_icons_always": [("v44_tray_icons", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer", "EnableAutoTray", core.REG_DWORD, 0)],
    "explorer_separate_process": [("v44_explorer_process", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "SeparateProcess", core.REG_DWORD, 1)],
    "full_path_title": [("v44_full_path", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\CabinetState", "FullPath", core.REG_DWORD, 1)],
    "autoplay_off": [
        ("v44_autoplay_1", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\AutoplayHandlers", "DisableAutoplay", core.REG_DWORD, 1),
        ("v44_autoplay_2", "HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Explorer", "NoDriveTypeAutoRun", core.REG_DWORD, 255),
    ],
    "advertising_id_off": [("v44_ad_id", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", core.REG_DWORD, 0)],
    "shared_experiences_off": [("v44_shared", "HKLM", r"SOFTWARE\Policies\Microsoft\Windows\System", "EnableCdp", core.REG_DWORD, 0)],
    "edge_background_off": [
        ("v44_edge_1", "HKLM", r"SOFTWARE\Policies\Microsoft\Edge", "StartupBoostEnabled", core.REG_DWORD, 0),
        ("v44_edge_2", "HKLM", r"SOFTWARE\Policies\Microsoft\Edge", "BackgroundModeEnabled", core.REG_DWORD, 0),
        ("v44_edge_3", "HKLM", r"SOFTWARE\Policies\Microsoft\Edge", "HideFirstRunExperience", core.REG_DWORD, 1),
    ],
    "device_metadata_off": [("v44_device_metadata", "HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Device Metadata", "PreventDeviceMetadataFromNetwork", core.REG_DWORD, 1)],
    "welcome_experience_off": [
        ("v44_welcome_1", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-310093Enabled", core.REG_DWORD, 0),
        ("v44_welcome_2", "HKCU", r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-338389Enabled", core.REG_DWORD, 0),
    ],
    "fast_startup_off": [("v44_fast_startup", "HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Power", "HiberbootEnabled", core.REG_DWORD, 0)],
    "driver_updates_off": [("v44_driver_updates", "HKLM", r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate", "ExcludeWUDriversInQualityUpdate", core.REG_DWORD, 1)],
    "store_auto_updates_off": [("v44_store_updates", "HKLM", r"SOFTWARE\Policies\Microsoft\WindowsStore", "AutoDownload", core.REG_DWORD, 2)],
    "ultra_mmcss_safe": [
        (
            "ultra_system_responsiveness",
            "HKLM",
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile",
            "SystemResponsiveness",
            core.REG_DWORD,
            10,
        ),
        (
            "ultra_games_gpu_priority",
            "HKLM",
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games",
            "GPU Priority",
            core.REG_DWORD,
            8,
        ),
        (
            "ultra_games_priority",
            "HKLM",
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games",
            "Priority",
            core.REG_DWORD,
            6,
        ),
        (
            "ultra_games_scheduling",
            "HKLM",
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games",
            "Scheduling Category",
            core.REG_SZ,
            "High",
        ),
        (
            "ultra_games_sfio",
            "HKLM",
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile\Tasks\Games",
            "SFIO Priority",
            core.REG_SZ,
            "High",
        ),
    ],
    "boost_visual_profile": [
        (
            "boost_visualfx_setting",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects",
            "VisualFXSetting",
            core.REG_DWORD,
            3,
        ),
        (
            "boost_drag_full_windows",
            "HKCU",
            r"Control Panel\Desktop",
            "DragFullWindows",
            core.REG_SZ,
            "1",
        ),
        (
            "boost_font_smoothing",
            "HKCU",
            r"Control Panel\Desktop",
            "FontSmoothing",
            core.REG_SZ,
            "2",
        ),
        (
            "boost_font_smoothing_type",
            "HKCU",
            r"Control Panel\Desktop",
            "FontSmoothingType",
            core.REG_DWORD,
            2,
        ),
        (
            "boost_icons_only",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
            "IconsOnly",
            core.REG_DWORD,
            0,
        ),
        (
            "boost_listview_alpha_select",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
            "ListviewAlphaSelect",
            core.REG_DWORD,
            0,
        ),
        (
            "boost_listview_shadow",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
            "ListviewShadow",
            core.REG_DWORD,
            0,
        ),
        (
            "boost_taskbar_animations",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
            "TaskbarAnimations",
            core.REG_DWORD,
            0,
        ),
        (
            "boost_min_animate",
            "HKCU",
            r"Control Panel\Desktop\WindowMetrics",
            "MinAnimate",
            core.REG_SZ,
            "0",
        ),
    ],
}

# legacy 100 optional tweaks
_TB_LEGACY_100_TWEAKS = [
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_capture_audio_off',
        'title': 'Oyun Kaydı Sesini Kapat',
        'description': 'Game DVR arka plan ses yakalamayı kapatır.',
        'accent': 'RED',
        'recommended': True,
        'edits': [
            ('t100_capture_audio_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\GameDVR', 'AudioCaptureEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_capture_cursor_off',
        'title': 'Oyun Kaydında İmleci Kapat',
        'description': 'Game DVR imleç yakalamayı kapatır.',
        'accent': 'GOLD',
        'recommended': False,
        'edits': [
            ('t100_capture_cursor_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\GameDVR', 'CursorCaptureEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_capture_history_off',
        'title': 'Geçmiş Oyun Kaydını Kapat',
        'description': 'Arka planda geçmiş görüntü tamponunu kapatır.',
        'accent': 'RED',
        'recommended': True,
        'edits': [
            ('t100_capture_history_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\GameDVR', 'HistoricalCaptureEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_capture_mic_off',
        'title': 'Oyun Kaydı Mikrofonunu Kapat',
        'description': 'Game DVR mikrofon yakalamayı kapatır.',
        'accent': 'GOLD',
        'recommended': False,
        'edits': [
            ('t100_capture_mic_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\GameDVR', 'MicrophoneCaptureEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_gamebar_startup_off',
        'title': 'Game Bar Açılış Panelini Kapat',
        'description': 'Game Bar başlangıç paneli ve ilk kullanım gösterimini azaltır.',
        'accent': 'RED',
        'recommended': True,
        'edits': [
            ('t100_gamebar_startup_off_1', 'HKCU', 'Software\\Microsoft\\GameBar', 'ShowStartupPanel', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_gamebar_tips_off',
        'title': 'Game Bar İpuçlarını Kapat',
        'description': 'Oyun sırasında Game Bar ipuçlarını azaltır.',
        'accent': 'GOLD',
        'recommended': True,
        'edits': [
            ('t100_gamebar_tips_off_1', 'HKCU', 'Software\\Microsoft\\GameBar', 'GamePanelStartupTipIndex', core.REG_DWORD, 3),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_menu_delay_fast',
        'title': 'Menü Gecikmesini Sıfırla',
        'description': 'Windows menülerinin açılma gecikmesini azaltır.',
        'accent': 'ACCENT',
        'recommended': True,
        'edits': [
            ('t100_menu_delay_fast_1', 'HKCU', 'Control Panel\\Desktop', 'MenuShowDelay', core.REG_SZ, '0'),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_mouse_hover_fast',
        'title': 'Fare Hover Süresini Azalt',
        'description': 'Hover açılma gecikmesini 10 ms yapar.',
        'accent': 'ACCENT_2',
        'recommended': True,
        'edits': [
            ('t100_mouse_hover_fast_1', 'HKCU', 'Control Panel\\Mouse', 'MouseHoverTime', core.REG_SZ, '10'),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_mouse_trails_off',
        'title': 'Fare İzlerini Kapat',
        'description': 'İşaretçi izlerini tamamen kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_mouse_trails_off_1', 'HKCU', 'Control Panel\\Mouse', 'MouseTrails', core.REG_SZ, '0'),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_keyboard_delay_fast',
        'title': 'Klavye Tekrar Gecikmesini Azalt',
        'description': 'Klavye tekrar gecikmesini en kısa seviyeye getirir.',
        'accent': 'ACCENT',
        'recommended': True,
        'edits': [
            ('t100_keyboard_delay_fast_1', 'HKCU', 'Control Panel\\Keyboard', 'KeyboardDelay', core.REG_SZ, '0'),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_keyboard_speed_max',
        'title': 'Klavye Tekrar Hızını Artır',
        'description': 'Klavye tekrar hızını en yüksek seviyeye getirir.',
        'accent': 'ACCENT_2',
        'recommended': True,
        'edits': [
            ('t100_keyboard_speed_max_1', 'HKCU', 'Control Panel\\Keyboard', 'KeyboardSpeed', core.REG_SZ, '31'),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_foreground_lock_zero',
        'title': 'Ön Plan Kilidini Kaldır',
        'description': 'Uygulamaların ön plana geçiş beklemesini azaltır.',
        'accent': 'GOLD',
        'recommended': False,
        'edits': [
            ('t100_foreground_lock_zero_1', 'HKCU', 'Control Panel\\Desktop', 'ForegroundLockTimeout', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_low_level_hooks_timeout',
        'title': 'Hook Zaman Aşımını 1 sn Yap',
        'description': 'Takılan düşük seviye klavye/fare hook işlemlerinin beklemesini sınırlar.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_low_level_hooks_timeout_1', 'HKCU', 'Control Panel\\Desktop', 'LowLevelHooksTimeout', core.REG_SZ, '1000'),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_hung_app_timeout',
        'title': 'Takılan Uygulama Süresini Azalt',
        'description': 'Yanıt vermeyen uygulama algılama süresini 2 saniyeye düşürür.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_hung_app_timeout_1', 'HKCU', 'Control Panel\\Desktop', 'HungAppTimeout', core.REG_SZ, '2000'),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_wait_kill_app_timeout',
        'title': 'Uygulama Kapanış Beklemesini Azalt',
        'description': 'Oturum kapanışında uygulama beklemesini 5 saniyeye indirir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_wait_kill_app_timeout_1', 'HKCU', 'Control Panel\\Desktop', 'WaitToKillAppTimeout', core.REG_SZ, '5000'),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_minimize_animation_off',
        'title': 'Küçültme Animasyonunu Kapat',
        'description': 'Pencere küçültme ve büyütme animasyonunu kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_minimize_animation_off_1', 'HKCU', 'Control Panel\\Desktop\\WindowMetrics', 'MinAnimate', core.REG_SZ, '0'),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_cursor_shadow_off',
        'title': 'İmleç Gölgesini Kapat',
        'description': 'Fare imleci gölgesini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_cursor_shadow_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'CursorShadow', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_listview_alpha_off',
        'title': 'Liste Seçim Efektini Kapat',
        'description': 'Explorer yarı saydam seçim efektini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_listview_alpha_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'ListviewAlphaSelect', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_taskbar_animation_off',
        'title': 'Görev Çubuğu Animasyonunu Kapat',
        'description': 'Görev çubuğu animasyonlarını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_taskbar_animation_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'TaskbarAnimations', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Oyun ve Gecikme',
        'key': 't100_aero_peek_off',
        'title': 'Masaüstü Peek Efektini Kapat',
        'description': 'Görev çubuğu masaüstü önizleme efektini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_aero_peek_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'DisablePreviewDesktop', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_background_apps_user_off',
        'title': 'Arka Plan Uygulamalarını Kapat',
        'description': 'Mevcut kullanıcı için Store uygulamalarının arka planda çalışmasını kapatır.',
        'accent': 'RED',
        'recommended': True,
        'edits': [
            ('t100_background_apps_user_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\BackgroundAccessApplications', 'GlobalUserDisabled', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_background_apps_policy_off',
        'title': 'Arka Plan Uygulama Politikasını Kapat',
        'description': 'Windows uygulamalarının arka plan iznini politika üzerinden kapatır.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_background_apps_policy_off_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\AppPrivacy', 'LetAppsRunInBackground', core.REG_DWORD, 2),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_notification_sound_off',
        'title': 'Bildirim Sesini Kapat',
        'description': 'Windows toast bildirim sesini kapatır.',
        'accent': 'GOLD',
        'recommended': True,
        'edits': [
            ('t100_notification_sound_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Notifications\\Settings', 'NOC_GLOBAL_SETTING_ALLOW_NOTIFICATION_SOUND', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_toasts_off',
        'title': 'Toast Bildirimlerini Kapat',
        'description': 'Tüm toast bildirimlerini kapatır; mesaj bildirimleri görünmez.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_toasts_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\PushNotifications', 'ToastEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_feedback_never',
        'title': 'Geri Bildirim Sıklığını Kapat',
        'description': 'Windows geri bildirim istemlerini devre dışı bırakır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_feedback_never_1', 'HKCU', 'Software\\Microsoft\\Siuf\\Rules', 'NumberOfSIUFInPeriod', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_tailored_off',
        'title': 'Kişiselleştirilmiş Deneyimleri Kapat',
        'description': 'Tanılama verisine dayalı kişiselleştirilmiş önerileri kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_tailored_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Privacy', 'TailoredExperiencesWithDiagnosticDataEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_activity_publish_off',
        'title': 'Etkinlik Geçmişi Yayınını Kapat',
        'description': 'Etkinlik geçmişinin yayınlanmasını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_activity_publish_off_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\System', 'PublishUserActivities', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_activity_upload_off',
        'title': 'Etkinlik Geçmişi Yüklemeyi Kapat',
        'description': 'Etkinlik geçmişinin buluta yüklenmesini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_activity_upload_off_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\System', 'UploadUserActivities', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_activity_feed_off',
        'title': 'Etkinlik Akışını Kapat',
        'description': 'Windows etkinlik akışını devre dışı bırakır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_activity_feed_off_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\System', 'EnableActivityFeed', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_clipboard_sync_off',
        'title': 'Bulut Pano Eşitlemesini Kapat',
        'description': 'Pano içeriğinin cihazlar arasında eşitlenmesini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_clipboard_sync_off_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\System', 'AllowCrossDeviceClipboard', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_clipboard_history_off',
        'title': 'Pano Geçmişini Kapat',
        'description': 'Windows pano geçmişini kapatır.',
        'accent': 'GOLD',
        'recommended': False,
        'edits': [
            ('t100_clipboard_history_off_1', 'HKCU', 'Software\\Microsoft\\Clipboard', 'EnableClipboardHistory', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_online_speech_off',
        'title': 'Çevrim İçi Konuşmayı Kapat',
        'description': 'Çevrim içi konuşma tanımayı kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_online_speech_off_1', 'HKCU', 'Software\\Microsoft\\Speech_OneCore\\Settings\\OnlineSpeechPrivacy', 'HasAccepted', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_input_personalization_off',
        'title': 'Yazma Kişiselleştirmesini Kapat',
        'description': 'Yazma ve mürekkep kişiselleştirme verisini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_input_personalization_off_1', 'HKCU', 'Software\\Microsoft\\InputPersonalization', 'RestrictImplicitTextCollection', core.REG_DWORD, 1),
            ('t100_input_personalization_off_2', 'HKCU', 'Software\\Microsoft\\InputPersonalization', 'RestrictImplicitInkCollection', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_handwriting_sharing_off',
        'title': 'El Yazısı Veri Paylaşımını Kapat',
        'description': 'El yazısı örneklerinin paylaşılmasını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_handwriting_sharing_off_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\TabletPC', 'PreventHandwritingDataSharing', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_location_apps_off',
        'title': 'Uygulama Konum Erişimini Kapat',
        'description': 'Uygulamaların konuma erişimini kapatır.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_location_apps_off_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\AppPrivacy', 'LetAppsAccessLocation', core.REG_DWORD, 2),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_telemetry_basic',
        'title': 'Tanılama Verisini Temele İndir',
        'description': 'Desteklenen sürümlerde tanılama seviyesini gerekli düzeye indirir.',
        'accent': 'GOLD',
        'recommended': False,
        'edits': [
            ('t100_telemetry_basic_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\DataCollection', 'AllowTelemetry', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_diagnostic_tailored_off',
        'title': 'Tanılama Kişiselleştirmesini Kapat',
        'description': 'Tanılama tabanlı kişiselleştirme politikasını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_diagnostic_tailored_off_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\CloudContent', 'DisableTailoredExperiencesWithDiagnosticData', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_consumer_features_off',
        'title': 'Microsoft Tüketici Özelliklerini Kapat',
        'description': 'Önerilen tüketici uygulamalarını ve promosyon kurulumlarını azaltır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_consumer_features_off_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\CloudContent', 'DisableWindowsConsumerFeatures', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_silent_apps_off',
        'title': 'Sessiz Uygulama Kurulumunu Kapat',
        'description': 'Content Delivery Manager sessiz uygulama kurulumlarını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_silent_apps_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'SilentInstalledAppsEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Arka Plan ve Telemetri',
        'key': 't100_search_highlights_off',
        'title': 'Arama Vurgularını Kapat',
        'description': 'Windows arama kutusundaki gündem ve vurguları kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_search_highlights_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\SearchSettings', 'IsDynamicSearchBoxEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_explorer_this_pc',
        'title': 'Explorer Bu Bilgisayar ile Açılsın',
        'description': 'Dosya Gezgini açılış hedefini Bu Bilgisayar yapar.',
        'accent': 'ACCENT',
        'recommended': True,
        'edits': [
            ('t100_explorer_this_pc_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'LaunchTo', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_explorer_compact',
        'title': 'Explorer Kompakt Görünüm',
        'description': 'Dosya Gezgini öğe boşluklarını azaltır.',
        'accent': 'ACCENT_2',
        'recommended': True,
        'edits': [
            ('t100_explorer_compact_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'UseCompactMode', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_status_bar_on',
        'title': 'Explorer Durum Çubuğunu Aç',
        'description': 'Dosya Gezgini durum çubuğunu açar.',
        'accent': 'ACCENT',
        'recommended': False,
        'edits': [
            ('t100_status_bar_on_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'ShowStatusBar', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_recent_files_off',
        'title': 'Son Kullanılan Dosyaları Gizle',
        'description': 'Explorer ana sayfasındaki son dosyaları kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_recent_files_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer', 'ShowRecent', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_frequent_folders_off',
        'title': 'Sık Kullanılan Klasörleri Gizle',
        'description': 'Explorer ana sayfasındaki sık klasörleri kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_frequent_folders_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer', 'ShowFrequent', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_show_all_folders',
        'title': 'Tüm Klasörleri Göster',
        'description': 'Gezinti bölmesinde tüm klasörleri gösterir.',
        'accent': 'ACCENT',
        'recommended': False,
        'edits': [
            ('t100_show_all_folders_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'NavPaneShowAllFolders', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_expand_current_folder',
        'title': 'Geçerli Klasöre Otomatik Genişlet',
        'description': 'Gezinti ağacını açık klasöre otomatik genişletir.',
        'accent': 'ACCENT',
        'recommended': False,
        'edits': [
            ('t100_expand_current_folder_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'NavPaneExpandToCurrentFolder', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_info_tips_off',
        'title': 'Explorer Bilgi İpuçlarını Kapat',
        'description': 'Dosya hover bilgi balonlarını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_info_tips_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'ShowInfoTip', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_sharing_wizard_off',
        'title': 'Paylaşım Sihirbazını Kapat',
        'description': 'Klasör seçeneklerindeki paylaşım sihirbazını kapatır.',
        'accent': 'GOLD',
        'recommended': False,
        'edits': [
            ('t100_sharing_wizard_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'SharingWizardOn', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_drive_letters_on',
        'title': 'Sürücü Harflerini Göster',
        'description': 'Explorer içinde sürücü harflerini gösterir.',
        'accent': 'ACCENT',
        'recommended': False,
        'edits': [
            ('t100_drive_letters_on_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'ShowDriveLettersFirst', core.REG_DWORD, 4),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_empty_drives_on',
        'title': 'Boş Sürücüleri Göster',
        'description': 'Boş kart okuyucu ve sürücüleri gizlemez.',
        'accent': 'ACCENT',
        'recommended': False,
        'edits': [
            ('t100_empty_drives_on_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'HideDrivesWithNoMedia', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_encrypted_color_on',
        'title': 'Şifreli Dosyaları Renkli Göster',
        'description': 'EFS sıkıştırılmış/şifreli dosya adlarını renkli gösterir.',
        'accent': 'ACCENT_2',
        'recommended': False,
        'edits': [
            ('t100_encrypted_color_on_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'ShowEncryptCompressedColor', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_shortcut_suffix_off',
        'title': 'Kısayol Yazısını Kaldır',
        'description': 'Yeni kısayol adlarındaki “- Kısayol” ekini kaldırır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_shortcut_suffix_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer', 'link', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_classic_context_menu',
        'title': 'Klasik Sağ Tık Menüsü',
        'description': 'Windows 11 klasik tam sağ tık menüsünü etkinleştirir.',
        'accent': 'GOLD',
        'recommended': False,
        'edits': [
            ('t100_classic_context_menu_1', 'HKCU', 'Software\\Classes\\CLSID\\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\\InprocServer32', '', core.REG_SZ, ''),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_snap_suggestions_off',
        'title': 'Snap Önerilerini Kapat',
        'description': 'Pencere yakalama sonrası diğer uygulama önerilerini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_snap_suggestions_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'SnapAssist', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_snap_layout_hover_off',
        'title': 'Snap Layout Hoverı Kapat',
        'description': 'Büyüt düğmesi üstündeki snap yerleşim açılırını kapatır.',
        'accent': 'GREEN',
        'recommended': False,
        'edits': [
            ('t100_snap_layout_hover_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'EnableSnapAssistFlyout', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_alt_tab_edge_tabs_off',
        'title': 'Alt-Tab Edge Sekmelerini Kapat',
        'description': 'Alt-Tab görünümünde Edge sekmelerini göstermez.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_alt_tab_edge_tabs_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'MultiTaskingAltTabFilter', core.REG_DWORD, 3),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_start_recent_off',
        'title': 'Başlat Son Öğeleri Kapat',
        'description': 'Başlat menüsünde son açılan öğeleri kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_start_recent_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'Start_TrackDocs', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_start_most_used_off',
        'title': 'Başlat En Çok Kullanılanları Kapat',
        'description': 'Başlat menüsünde en çok kullanılan uygulama takibini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_start_most_used_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'Start_TrackProgs', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Explorer ve Masaüstü',
        'key': 't100_start_account_notify_off',
        'title': 'Başlat Hesap Bildirimlerini Kapat',
        'description': 'Başlat menüsündeki hesap rozetlerini ve bildirimlerini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_start_account_notify_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'Start_AccountNotifications', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_appdiagnostics',
        'title': 'Uygulama Tanılama İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_appdiagnostics_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\appDiagnostics', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_useraccountinformation',
        'title': 'Hesap Bilgisi İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_useraccountinformation_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\userAccountInformation', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_contacts',
        'title': 'Kişiler İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_contacts_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\contacts', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_appointments',
        'title': 'Takvim İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_appointments_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\appointments', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_phonecallhistory',
        'title': 'Arama Geçmişi İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_phonecallhistory_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\phoneCallHistory', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_email',
        'title': 'E-posta İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_email_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\email', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_userdatatasks',
        'title': 'Görevler İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_userdatatasks_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\userDataTasks', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_chat',
        'title': 'Mesajlaşma İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_chat_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\chat', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_radios',
        'title': 'Radyo Kontrol İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_radios_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\radios', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_bluetoothsync',
        'title': 'Bluetooth Eşitleme İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_bluetoothsync_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\bluetoothSync', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_voiceactivation',
        'title': 'Sesle Etkinleştirme İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_voiceactivation_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\voiceActivation', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_phonecall',
        'title': 'Telefon Araması İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_phonecall_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\phoneCall', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_documentslibrary',
        'title': 'Belgeler Kütüphanesi İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_documentslibrary_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\documentsLibrary', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_pictureslibrary',
        'title': 'Resimler Kütüphanesi İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_pictureslibrary_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\picturesLibrary', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_videoslibrary',
        'title': 'Videolar Kütüphanesi İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_videoslibrary_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\videosLibrary', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_broadfilesystemaccess',
        'title': 'Geniş Dosya Sistemi İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_broadfilesystemaccess_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\broadFileSystemAccess', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_downloadsfolder',
        'title': 'İndirilenler Klasörü İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_downloadsfolder_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\downloadsFolder', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_location',
        'title': 'Konum İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_location_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\location', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_webcam',
        'title': 'Kamera İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_webcam_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\webcam', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Uygulama İzinleri',
        'key': 't100_perm_microphone',
        'title': 'Mikrofon İznini Kapat',
        'description': 'Uygulamaların bu yeteneğe erişimini Deny yapar; bazı uygulama özellikleri çalışmayabilir.',
        'accent': 'RED',
        'recommended': False,
        'edits': [
            ('t100_perm_microphone_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\microphone', 'Value', core.REG_SZ, 'Deny'),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_no_auto_reboot',
        'title': 'Oturum Açıkken Otomatik Yeniden Başlatmayı Kapat',
        'description': 'Windows Update oturum açıkken otomatik yeniden başlatmaz.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_no_auto_reboot_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate\\AU', 'NoAutoRebootWithLoggedOnUsers', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_restart_notifications_on',
        'title': 'Yeniden Başlatma Bildirimini Aç',
        'description': 'Güncelleme yeniden başlatma gerektirdiğinde bildirim gösterir.',
        'accent': 'ACCENT',
        'recommended': False,
        'edits': [
            ('t100_restart_notifications_on_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate', 'SetAutoRestartNotificationDisable', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_active_hours_range',
        'title': 'Aktif Saat Aralığını Genişlet',
        'description': 'Windows Update aktif saat aralığını 18 saate çıkarır.',
        'accent': 'ACCENT',
        'recommended': False,
        'edits': [
            ('t100_active_hours_range_1', 'HKLM', 'SOFTWARE\\Microsoft\\WindowsUpdate\\UX\\Settings', 'ActiveHoursMaxRange', core.REG_DWORD, 18),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_do_http_only',
        'title': 'Delivery Optimization P2P Kapat',
        'description': 'Güncelleme dağıtımını internet HTTP moduna alır; eşler arası paylaşımı kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_do_http_only_1', 'HKLM', 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\DeliveryOptimization\\Config', 'DODownloadMode', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_do_cache_age',
        'title': 'Delivery Optimization Önbelleğini Kısalt',
        'description': 'Güncelleme önbellek yaşını 1 güne indirir.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_do_cache_age_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\DeliveryOptimization', 'DOMaxCacheAge', core.REG_DWORD, 86400),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_do_cache_size',
        'title': 'Delivery Optimization Önbelleğini Sınırla',
        'description': 'Güncelleme önbelleğini diskin yüzde 5’i ile sınırlar.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_do_cache_size_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\DeliveryOptimization', 'DOMaxCacheSize', core.REG_DWORD, 5),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_maps_auto_update_off',
        'title': 'Haritalar Otomatik Güncellemeyi Kapat',
        'description': 'Çevrim dışı haritaların otomatik güncellenmesini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_maps_auto_update_off_1', 'HKLM', 'SYSTEM\\Maps', 'AutoUpdateEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_store_video_autoplay_off',
        'title': 'Store Video Otomatik Oynatmayı Kapat',
        'description': 'Microsoft Store tanıtım videolarının otomatik oynatılmasını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_store_video_autoplay_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'VideoAutoPlayEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_lock_slideshow_off',
        'title': 'Kilit Ekranı Slayt Gösterisini Kapat',
        'description': 'Kilit ekranı slayt gösterisini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_lock_slideshow_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Lock Screen', 'SlideshowEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_lock_funfacts_off',
        'title': 'Kilit Ekranı İpuçlarını Kapat',
        'description': 'Kilit ekranı eğlenceli bilgiler ve ipuçlarını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_lock_funfacts_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'RotatingLockScreenOverlayEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_suggested_apps_338388_off',
        'title': 'Önerilen Uygulama İçeriği 1 Kapat',
        'description': 'Content Delivery öneri kanalını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_suggested_apps_338388_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'SubscribedContent-338388Enabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_suggested_apps_338389_off',
        'title': 'Önerilen Uygulama İçeriği 2 Kapat',
        'description': 'Content Delivery öneri kanalını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_suggested_apps_338389_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'SubscribedContent-338389Enabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_oem_apps_off',
        'title': 'OEM Önerilen Uygulamaları Kapat',
        'description': 'OEM tarafından önerilen uygulama kurulumlarını azaltır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_oem_apps_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'OemPreInstalledAppsEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_preinstalled_apps_off',
        'title': 'Ön Yüklü Uygulama Önerilerini Kapat',
        'description': 'PreInstalledApps öneri kanalını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_preinstalled_apps_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'PreInstalledAppsEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_preinstalled_apps_ever_off',
        'title': 'Ön Yüklü Uygulama Tekrarını Kapat',
        'description': 'PreInstalledAppsEverEnabled kanalını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_preinstalled_apps_ever_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'PreInstalledAppsEverEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_system_pane_suggestions_off',
        'title': 'Ayarlar Önerilerini Kapat',
        'description': 'Ayarlar ve sistem paneli önerilerini kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_system_pane_suggestions_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'SystemPaneSuggestionsEnabled', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_first_logon_animation_off',
        'title': 'İlk Oturum Animasyonunu Kapat',
        'description': 'Yeni hesap ilk oturum animasyonunu kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_first_logon_animation_off_1', 'HKLM', 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System', 'EnableFirstLogonAnimation', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_verbose_status_on',
        'title': 'Ayrıntılı Açılış Durumunu Aç',
        'description': 'Açılış ve kapanış sırasında ayrıntılı durum mesajlarını gösterir.',
        'accent': 'ACCENT',
        'recommended': False,
        'edits': [
            ('t100_verbose_status_on_1', 'HKLM', 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System', 'VerboseStatus', core.REG_DWORD, 1),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_maintenance_wake_off',
        'title': 'Otomatik Bakım Uyandırmasını Kapat',
        'description': 'Otomatik bakımın bilgisayarı uyandırmasını kapatır.',
        'accent': 'GREEN',
        'recommended': True,
        'edits': [
            ('t100_maintenance_wake_off_1', 'HKLM', 'SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Schedule\\Maintenance', 'WakeUp', core.REG_DWORD, 0),
        ],
    },
    {
        'category': 'Sistem ve İçerik',
        'key': 't100_error_reporting_consent',
        'title': 'Hata Raporlama İstemini Kapat',
        'description': 'Windows Error Reporting onay istemlerini kapatır.',
        'accent': 'GOLD',
        'recommended': False,
        'edits': [
            ('t100_error_reporting_consent_1', 'HKCU', 'Software\\Microsoft\\Windows\\Windows Error Reporting', 'DontShowUI', core.REG_DWORD, 1),
        ],
    },
]

def _tb_tweak(category, key, title, description, accent="ACCENT", recommended=False, edits=None):
    return {
        "category": category,
        "key": key,
        "title": title,
        "description": description,
        "accent": accent,
        "recommended": bool(recommended),
        "edits": list(edits or []),
    }


_TB_REMOVED_LEGACY_KEYS = {
    "t100_capture_mic_off",
    "t100_background_apps_user_off",
    "t100_background_apps_policy_off",
    "t100_notification_sound_off",
    "t100_toasts_off",
    "t100_perm_webcam",
    "t100_perm_microphone",
    "t100_location_apps_off",
    "t100_start_most_used_off",
    "t100_suggested_apps_338389_off",
}

TB_200_TWEAKS = [
    dict(item)
    for item in _TB_LEGACY_100_TWEAKS
    if item.get("key") not in _TB_REMOVED_LEGACY_KEYS
]
TB_200_TWEAKS.extend([
    _tb_tweak('Oyun Temeli', 'game_mode', 'Windows Oyun Modunu Aç', 'Windows oyun odaklı zamanlamayı etkinleştirir.', 'ACCENT', True),
    _tb_tweak('Oyun Temeli', 'game_dvr_off', 'Game DVR Kaydını Kapat', 'Arka plan oyun kaydı ve yakalama yükünü azaltır.', 'RED', True),
    _tb_tweak('Oyun Temeli', 'hags', 'GPU Zamanlamasını Aç', 'Desteklenen sistemlerde donanım hızlandırmalı GPU zamanlamasını açar.', 'ACCENT_2', True),
    _tb_tweak('Oyun Temeli', 'mouse_accel_off', 'Fare Hızlandırmasını Kapat', 'İşaretçi hızlandırmasını kapatarak daha tutarlı nişan hissi sağlar.', 'GREEN', True),
    _tb_tweak('Oyun Temeli', 'focus_assist_off', 'Odak Yardımını Kapat', 'Windows Odak Yardımı davranışını kapatır.', 'GOLD', False),
    _tb_tweak('Oyun Temeli', 'power_throttle_off', 'Güç Kısıtlamasını Kapat', 'Uygulamaların güç kısıtlama politikasını azaltır.', 'ACCENT', True),
    _tb_tweak('Oyun Temeli', 'hpet_cleanup', 'Zorlanmış Zamanlayıcı Ayarlarını Temizle', 'BCDEdit ile zorlanmış zamanlayıcı seçeneklerini varsayılana döndürür.', 'GREEN', True),
    _tb_tweak('Oyun Temeli', 'msi_mode', 'Desteklenen GPU MSI Modu', 'Desteklenen ekran kartlarında MSI kesme modunu etkinleştirmeyi dener.', 'ACCENT_2', True),
    _tb_tweak('Oyun Temeli', 'xbox_cleanup', 'Xbox Arka Plan Bileşenlerini Temizle', 'Kullanılmayan Xbox servis ve uygulamalarını azaltır.', 'RED', False),
    _tb_tweak('Oyun Temeli', 'mpo_off', 'MPO Katmanını Kapat', 'Bazı sistemlerdeki titreme ve görüntü sorunları için MPO katmanını kapatır.', 'GOLD', False),
    _tb_tweak('Oyun Temeli', 'fullscreen_opt_off', 'Tam Ekran Optimizasyonunu Kapat', 'Bazı oyunlarda Windows tam ekran optimizasyonunu kapatır.', 'GOLD', False),
    _tb_tweak('Windows ve Explorer', 'dark_theme', 'Karanlık Windows Teması', 'Windows uygulama ve sistem temasını koyu yapar.', 'ACCENT_2', False),
    _tb_tweak('Windows ve Explorer', 'long_paths', 'Uzun Dosya Yollarını Aç', '260 karakterden uzun dosya yollarını destekler.', 'GREEN', True),
    _tb_tweak('Windows ve Explorer', 'file_extensions', 'Dosya Uzantılarını Göster', 'Bilinen dosya uzantılarını görünür yapar.', 'ACCENT', True),
    _tb_tweak('Windows ve Explorer', 'hidden_files', 'Gizli Dosyaları Göster', 'Gizli dosya ve klasörleri görünür yapar.', 'GOLD', False),
    _tb_tweak('Windows ve Explorer', 'lock_screen_off', 'Kilit Ekranını Kapat', 'Desteklenen Windows sürümlerinde kilit ekranını atlar.', 'RED', False),
    _tb_tweak('Windows ve Explorer', 'bing_search_off', 'Başlat Bing Aramasını Kapat', 'Başlat menüsündeki web arama sonuçlarını azaltır.', 'ACCENT', True),
    _tb_tweak('Windows ve Explorer', 'recommendations_off', 'Başlat Önerilerini Kapat', 'Başlat menüsündeki önerilen içerikleri azaltır.', 'GREEN', True),
    _tb_tweak('Windows ve Explorer', 'taskbar_search_icon', 'Aramayı Simge Olarak Göster', 'Görev çubuğunda arama kutusu yerine simge kullanır.', 'ACCENT_2', True),
    _tb_tweak('Windows ve Explorer', 'taskview_off', 'Görev Görünümünü Gizle', 'Görev çubuğundaki Görev Görünümü düğmesini gizler.', 'GOLD', True),
    _tb_tweak('Windows ve Explorer', 'numlock_on', 'Num Lock Açık Başlasın', 'Oturum açılışında Num Lock durumunu açık tutar.', 'ACCENT', False),
    _tb_tweak('Windows ve Explorer', 'sticky_keys_off', 'Yapışkan Tuş Kısayollarını Kapat', 'Oyun sırasında erişilebilirlik kısayollarının açılmasını önler.', 'GREEN', True),
    _tb_tweak('Windows ve Explorer', 'taskbar_badges_off', 'Görev Çubuğu Rozetlerini Kapat', 'Uygulama bildirim rozetlerini gizler.', 'ACCENT_2', True),
    _tb_tweak('Windows ve Explorer', 'aero_shake_off', 'Aero Shake Özelliğini Kapat', 'Pencere sallayınca diğer pencerelerin küçülmesini kapatır.', 'GOLD', True),
    _tb_tweak('Windows ve Explorer', 'app_tracking_off', 'Uygulama Başlatma Takibini Kapat', 'Başlat menüsü uygulama kullanım takibini azaltır.', 'RED', True),
    _tb_tweak('Windows ve Explorer', 'sync_ads_off', 'Explorer Senkron Reklamlarını Kapat', 'Dosya Gezgini senkron sağlayıcı bildirimlerini gizler.', 'ACCENT', True),
    _tb_tweak('Windows ve Explorer', 'transparency_off', 'Şeffaflık Efektlerini Kapat', 'Windows şeffaflık efektlerini kapatır.', 'GREEN', True),
    _tb_tweak('Windows ve Explorer', 'widgets_off', 'Widgets Düğmesini Kapat', 'Görev çubuğu Widgets düğmesini gizler.', 'ACCENT_2', True),
    _tb_tweak('Windows ve Explorer', 'copilot_off', 'Copilot Düğmesini Kapat', 'Görev çubuğu Copilot düğmesini gizler.', 'GOLD', True),
    _tb_tweak('Windows ve Explorer', 'end_task_menu', 'Sağ Tıkta Görevi Sonlandır', 'Desteklenen Windows 11 sürümlerinde görev çubuğu menüsüne ekler.', 'RED', False),
    _tb_tweak('Windows ve Explorer', 'logon_blur_off', 'Oturum Açma Bulanıklığını Kapat', 'Oturum açma ekranındaki akrilik bulanıklığı kapatır.', 'ACCENT', True),
    _tb_tweak('Windows ve Explorer', 'windows_spotlight_off', 'Windows Spotlight İçeriğini Kapat', 'Masaüstü ve kilit ekranındaki Spotlight önerilerini azaltır.', 'GREEN', False),
    _tb_tweak('Windows ve Explorer', 'tray_icons_always', 'Tepsi Simgelerini Daima Göster', 'Bildirim alanı simgelerinin otomatik gizlenmesini kapatır.', 'ACCENT_2', False),
    _tb_tweak('Windows ve Explorer', 'explorer_separate_process', 'Explorer Ayrı İşlemde Çalışsın', 'Dosya Gezgini pencerelerini ayrı işlemde çalıştırır.', 'GOLD', True),
    _tb_tweak('Windows ve Explorer', 'full_path_title', 'Başlıkta Tam Yolu Göster', 'Explorer başlık çubuğunda tam klasör yolunu gösterir.', 'RED', False),
    _tb_tweak('Windows ve Explorer', 'autoplay_off', 'Otomatik Oynatmayı Kapat', 'Taşınabilir aygıtlar için otomatik oynatmayı kapatır.', 'ACCENT', True),
    _tb_tweak('Gizlilik ve Sistem', 'advertising_id_off', 'Reklam Kimliğini Kapat', 'Windows reklam kimliği kullanımını kapatır.', 'GREEN', True),
    _tb_tweak('Gizlilik ve Sistem', 'shared_experiences_off', 'Paylaşılan Deneyimleri Kapat', 'Cihazlar arası paylaşılan deneyimleri kapatır.', 'ACCENT_2', True),
    _tb_tweak('Gizlilik ve Sistem', 'edge_background_off', 'Edge Arka Plan Çalışmasını Kapat', 'Microsoft Edge arka plan uygulamalarını kapatır.', 'GOLD', True),
    _tb_tweak('Gizlilik ve Sistem', 'device_metadata_off', 'Aygıt Meta Verisi İndirmesini Kapat', 'Windows aygıt meta verisi indirmesini kapatır.', 'RED', False),
    _tb_tweak('Gizlilik ve Sistem', 'welcome_experience_off', 'Windows Hoş Geldiniz Deneyimini Kapat', 'Güncelleme sonrası öneri ve hoş geldiniz ekranlarını azaltır.', 'ACCENT', True),
    _tb_tweak('Gizlilik ve Sistem', 'fast_startup_off', 'Hızlı Başlatmayı Kapat', 'Sorunlu sürücü ve çift önyükleme durumları için Hızlı Başlatmayı kapatır.', 'GREEN', False),
    _tb_tweak('Gizlilik ve Sistem', 'driver_updates_off', 'Windows Update Sürücülerini Kapat', 'Windows Update üzerinden otomatik sürücü dağıtımını kapatır.', 'ACCENT_2', False),
    _tb_tweak('Gizlilik ve Sistem', 'store_auto_updates_off', 'Store Otomatik Güncellemelerini Kapat', 'Microsoft Store uygulama güncellemelerini otomatik indirmeyi kapatır.', 'GOLD', False),
    _tb_tweak('Gelişmiş Performans', 'ultra_mmcss_safe', 'MMCSS Güvenli Oyun Profili', 'Multimedya zamanlayıcısında güvenli oyun öncelik ayarlarını uygular.', 'GREEN', True),
    _tb_tweak('Gelişmiş Performans', 'ultra_cs2_session_priority', 'CS2 Oturum Önceliği', 'CS2 çalışıyorsa oturumluk işlem önceliğini yükseltir.', 'ACCENT', False),
    _tb_tweak('Gelişmiş Performans', 'trim_enable', 'SSD TRIM Desteğini Aç', 'Desteklenen SSD sürücülerinde TRIM/DeleteNotify desteğini açar.', 'ACCENT_2', True),
    _tb_tweak('Gelişmiş Performans', 'nvme_ac_performance', 'NVMe AC Performans Modu', 'Prize takılı kullanımda NVMe güç yönetimini performans odaklı yapar.', 'GOLD', True),
    _tb_tweak('Gelişmiş Performans', 'ntfs_memoryusage_2', 'NTFS Önbelleğini Artır', 'Yeterli RAM bulunan sistemlerde NTFS bellek kullanımını artırır.', 'RED', False),
    _tb_tweak('Gelişmiş Performans', 'ultra_v53_cpu_latency', 'CPU Gecikme Katmanı', 'İşlemci güç ve zamanlayıcı ayarlarını düşük gecikmeye göre düzenler.', 'ACCENT', True),
    _tb_tweak('Gelişmiş Performans', 'ultra_v53_storage_latency', 'Depolama Gecikme Katmanı', 'Depolama güç yönetimini gecikme odaklı düzenler.', 'GREEN', True),
    _tb_tweak('Gelişmiş Performans', 'ultra_v53_device_performance', 'Aygıt Performans Katmanı', 'Desteklenen aygıtlarda güç tasarrufu sınırlarını azaltır.', 'ACCENT_2', True),
    _tb_tweak('Gelişmiş Performans', 'ultra_v53_game_gpu', 'Seçili Oyuna Yüksek GPU Tercihi', 'Seçilen oyun EXE dosyasını yüksek performanslı GPU tercihine ekler.', 'GOLD', True),
    _tb_tweak('Gelişmiş Performans', 'ultra_v53_ethernet_safe', 'Güvenli Ethernet Gecikme Ayarı', 'Ethernet bağdaştırıcısında güvenli düşük gecikme ayarlarını uygular.', 'RED', True),
])
TB_200_TWEAKS.extend([
    _tb_tweak('Arama ve Başlat', 't200_cloud_search_off', 'Bulut Aramasını Kapat', 'Windows aramasında çevrim içi bulut sonuçlarını kapatır.', 'ACCENT', True, [('t200_cloud_search_off_1', 'HKLM', r'SOFTWARE\Policies\Microsoft\Windows\Windows Search', 'AllowCloudSearch', core.REG_DWORD, 0)]),
    _tb_tweak('Arama ve Başlat', 't200_web_search_policy_off', 'Web Arama Politikasını Kapat', 'Windows Search web sonuçlarını politika seviyesinde kapatır.', 'GREEN', True, [('t200_web_search_policy_off_1', 'HKLM', r'SOFTWARE\Policies\Microsoft\Windows\Windows Search', 'DisableWebSearch', core.REG_DWORD, 1)]),
    _tb_tweak('Arama ve Başlat', 't200_cortana_consent_off', 'Cortana İznini Kapat', 'Kullanıcı hesabında Cortana iznini kapatır.', 'ACCENT_2', True, [('t200_cortana_consent_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Search', 'CortanaConsent', core.REG_DWORD, 0)]),
    _tb_tweak('Arama ve Başlat', 't200_search_location_off', 'Aramanın Konum Kullanımını Kapat', 'Windows aramasının konum verisi kullanmasını kapatır.', 'GOLD', True, [('t200_search_location_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Search', 'AllowSearchToUseLocation', core.REG_DWORD, 0)]),
    _tb_tweak('Arama ve Başlat', 't200_cortana_lock_off', 'Kilit Ekranında Cortana’yı Kapat', 'Desteklenen sistemlerde Cortana’nın kilit ekranında çalışmasını kapatır.', 'RED', True, [('t200_cortana_lock_off_1', 'HKLM', r'SOFTWARE\Policies\Microsoft\Windows\Windows Search', 'AllowCortanaAboveLock', core.REG_DWORD, 0)]),
    _tb_tweak('Arama ve Başlat', 't200_search_device_history_off', 'Arama Aygıt Geçmişini Kapat', 'Arama için aygıt geçmişi kaydını kapatır.', 'ACCENT', True, [('t200_search_device_history_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Search', 'DeviceHistoryEnabled', core.REG_DWORD, 0)]),
    _tb_tweak('Arama ve Başlat', 't200_search_history_view_off', 'Arama Geçmişi Görünümünü Kapat', 'Arama geçmişinin arayüzde gösterilmesini kapatır.', 'GREEN', True, [('t200_search_history_view_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Search', 'HistoryViewEnabled', core.REG_DWORD, 0)]),
    _tb_tweak('Arama ve Başlat', 't200_connected_search_web_off', 'Bağlı Aramada Web’i Kapat', 'Bağlı Windows aramasının web sonuçlarını kullanmasını kapatır.', 'ACCENT_2', True, [('t200_connected_search_web_off_1', 'HKCU', r'Software\Microsoft\Windows\CurrentVersion\Search', 'ConnectedSearchUseWeb', core.REG_DWORD, 0)]),
    _tb_tweak('Arama ve Başlat', 't200_recently_added_apps_hide', 'Yeni Eklenen Uygulamaları Gizle', 'Başlat menüsünde yeni eklenen uygulama listesini gizler.', 'GOLD', False, [('t200_recently_added_apps_hide_1', 'HKCU', 'Software\\Policies\\Microsoft\\Windows\\Explorer', 'HideRecentlyAddedApps', core.REG_DWORD, 1)]),
    _tb_tweak('Görev Çubuğu ve Arayüz', 't200_taskbar_chat_off', 'Görev Çubuğu Sohbetini Kapat', 'Windows sohbet/Teams düğmesini görev çubuğundan gizler.', 'RED', True, [('t200_taskbar_chat_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'TaskbarMn', core.REG_DWORD, 0)]),
    _tb_tweak('Görev Çubuğu ve Arayüz', 't200_taskbar_left_align', 'Başlat Menüsünü Sola Hizala', 'Windows 11 görev çubuğu simgelerini sola hizalar.', 'ACCENT', False, [('t200_taskbar_left_align_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'TaskbarAl', core.REG_DWORD, 0)]),
    _tb_tweak('Görev Çubuğu ve Arayüz', 't200_clock_seconds_on', 'Saatte Saniyeleri Göster', 'Görev çubuğu saatinde saniyeleri gösterir.', 'GREEN', False, [('t200_clock_seconds_on_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'ShowSecondsInSystemClock', core.REG_DWORD, 1)]),
    _tb_tweak('Görev Çubuğu ve Arayüz', 't200_taskbar_never_combine', 'Görev Çubuğu Düğmelerini Birleştirme', 'Ana ekranda görev çubuğu düğmelerini ayrı gösterir.', 'ACCENT_2', False, [('t200_taskbar_never_combine_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'TaskbarGlomLevel', core.REG_DWORD, 2)]),
    _tb_tweak('Görev Çubuğu ve Arayüz', 't200_multimon_never_combine', 'İkinci Ekranda Düğmeleri Birleştirme', 'Çoklu monitörde görev çubuğu düğmelerini ayrı gösterir.', 'GOLD', False, [('t200_multimon_never_combine_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'MMTaskbarGlomLevel', core.REG_DWORD, 2)]),
    _tb_tweak('Görev Çubuğu ve Arayüz', 't200_balloon_tips_off', 'Eski Balon İpuçlarını Kapat', 'Eski tip sistem tepsisi balon bildirimlerini kapatır.', 'RED', True, [('t200_balloon_tips_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'EnableBalloonTips', core.REG_DWORD, 0)]),
    _tb_tweak('Görev Çubuğu ve Arayüz', 't200_foreground_flash_zero', 'Görev Çubuğu Yanıp Sönmesini Azalt', 'Arka plan uygulamalarının dikkat çekme yanıp sönmesini azaltır.', 'ACCENT', True, [('t200_foreground_flash_zero_1', 'HKCU', 'Control Panel\\Desktop', 'ForegroundFlashCount', core.REG_DWORD, 0)]),
    _tb_tweak('Görev Çubuğu ve Arayüz', 't200_cortana_button_off', 'Cortana Düğmesini Gizle', 'Desteklenen Windows sürümlerinde Cortana düğmesini gizler.', 'GREEN', True, [('t200_cortana_button_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'ShowCortanaButton', core.REG_DWORD, 0)]),
    _tb_tweak('Görev Çubuğu ve Arayüz', 't200_people_band_off', 'Kişiler Düğmesini Gizle', 'Desteklenen Windows sürümlerinde Kişiler düğmesini gizler.', 'ACCENT_2', True, [('t200_people_band_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced\\People', 'PeopleBand', core.REG_DWORD, 0)]),
    _tb_tweak('Explorer ve Dosyalar', 't200_merge_conflicts_on', 'Klasör Birleştirme Çakışmalarını Göster', 'Aynı adlı klasörlerde birleştirme çakışması uyarılarını gösterir.', 'GOLD', False, [('t200_merge_conflicts_on_1', 'HKCU', r'Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced', 'HideMergeConflicts', core.REG_DWORD, 0)]),
    _tb_tweak('Explorer ve Dosyalar', 't200_auto_check_select', 'Explorer Onay Kutularını Aç', 'Dosya seçim onay kutularını etkinleştirir.', 'RED', False, [('t200_auto_check_select_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'AutoCheckSelect', core.REG_DWORD, 1)]),
    _tb_tweak('Explorer ve Dosyalar', 't200_thumbnails_on', 'Küçük Resimleri Göster', 'Explorer içinde simge yerine küçük resim gösterimini açar.', 'ACCENT', True, [('t200_thumbnails_on_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'IconsOnly', core.REG_DWORD, 0)]),
    _tb_tweak('Explorer ve Dosyalar', 't200_thumbnail_cache_on', 'Küçük Resim Önbelleğini Aç', 'Küçük resim önbelleğinin kullanılmasına izin verir.', 'GREEN', True, [('t200_thumbnail_cache_on_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'DisableThumbnailCache', core.REG_DWORD, 0)]),
    _tb_tweak('Explorer ve Dosyalar', 't200_thumbnail_policy_on', 'Küçük Resim Politikasını Aç', 'Politika seviyesinde küçük resimlerin kapatılmasını önler.', 'ACCENT_2', True, [('t200_thumbnail_policy_on_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Policies\\Explorer', 'DisableThumbnails', core.REG_DWORD, 0)]),
    _tb_tweak('Explorer ve Dosyalar', 't200_network_thumbs_db_off', 'Ağ Klasörlerinde Thumbs.db Kapat', 'Ağ klasörlerinde thumbs.db oluşturulmasını kapatır.', 'GOLD', True, [('t200_network_thumbs_db_off_1', 'HKCU', 'Software\\Policies\\Microsoft\\Windows\\Explorer', 'DisableThumbsDBOnNetworkFolders', core.REG_DWORD, 1)]),
    _tb_tweak('Explorer ve Dosyalar', 't200_full_path_address_on', 'Adres Çubuğunda Tam Yolu Göster', 'Explorer adres çubuğunda tam yolu gösterir.', 'RED', False, [('t200_full_path_address_on_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\CabinetState', 'FullPathAddress', core.REG_DWORD, 1)]),
    _tb_tweak('Explorer ve Dosyalar', 't200_folder_content_tips_off', 'Klasör İçerik İpuçlarını Kapat', 'Klasör üstüne gelince içerik ipuçlarını kapatır.', 'ACCENT', True, [('t200_folder_content_tips_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'FolderContentsInfoTip', core.REG_DWORD, 0)]),
    _tb_tweak('Explorer ve Dosyalar', 't200_nav_libraries_on', 'Gezinti Bölmesinde Kitaplıkları Göster', 'Explorer gezinti bölmesinde Kitaplıklar bölümünü gösterir.', 'GREEN', False, [('t200_nav_libraries_on_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'NavPaneShowLibraries', core.REG_DWORD, 1)]),
    _tb_tweak('Gizlilik ve Bulut', 't200_language_optout', 'Dil Listesi Web Paylaşımını Kapat', 'Dil listesinin web siteleriyle paylaşılmasını azaltır.', 'ACCENT_2', True, [('t200_language_optout_1', 'HKCU', 'Control Panel\\International\\User Profile', 'HttpAcceptLanguageOptOut', core.REG_DWORD, 1)]),
    _tb_tweak('Gizlilik ve Bulut', 't200_harvest_contacts_off', 'Kişi Toplama Özelliğini Kapat', 'Yazma kişiselleştirmesi için kişi toplama özelliğini kapatır.', 'GOLD', True, [('t200_harvest_contacts_off_1', 'HKCU', 'Software\\Microsoft\\InputPersonalization\\TrainedDataStore', 'HarvestContacts', core.REG_DWORD, 0)]),
    _tb_tweak('Gizlilik ve Bulut', 't200_content_delivery_off', 'İçerik Dağıtımını Kapat', 'Windows öneri içeriklerinin dağıtımını azaltır.', 'RED', True, [('t200_content_delivery_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'ContentDeliveryAllowed', core.REG_DWORD, 0)]),
    _tb_tweak('Gizlilik ve Bulut', 't200_feature_management_off', 'Öneri Özellik Yönetimini Kapat', 'İçerik dağıtımındaki özellik yönetimi akışını kapatır.', 'ACCENT', True, [('t200_feature_management_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'FeatureManagementEnabled', core.REG_DWORD, 0)]),
    _tb_tweak('Gizlilik ve Bulut', 't200_soft_landing_off', 'Windows Soft Landing İpuçlarını Kapat', 'Windows özellik tanıtım ve ipuçlarını azaltır.', 'GREEN', True, [('t200_soft_landing_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'SoftLandingEnabled', core.REG_DWORD, 0)]),
    _tb_tweak('Gizlilik ve Bulut', 't200_rotating_lock_off', 'Dönen Kilit Ekranı İçeriğini Kapat', 'Kilit ekranındaki dönen çevrim içi içeriği kapatır.', 'ACCENT_2', True, [('t200_rotating_lock_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'RotatingLockScreenEnabled', core.REG_DWORD, 0)]),
    _tb_tweak('Gizlilik ve Bulut', 't200_subscribed_338393_off', 'Öneri İçeriği 338393 Kapat', 'Windows öneri içeriği kanalını kapatır.', 'GOLD', True, [('t200_subscribed_338393_off_1', 'HKCU', r'Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SubscribedContent-338393Enabled', core.REG_DWORD, 0)]),
    _tb_tweak('Gizlilik ve Bulut', 't200_subscribed_353694_off', 'Öneri İçeriği 353694 Kapat', 'Windows öneri içeriği kanalını kapatır.', 'RED', True, [('t200_subscribed_353694_off_1', 'HKCU', r'Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SubscribedContent-353694Enabled', core.REG_DWORD, 0)]),
    _tb_tweak('Gizlilik ve Bulut', 't200_subscribed_314559_off', 'İpucu İçeriği 314559 Kapat', 'Windows ipucu ve öneri içeriği kanalını kapatır.', 'ACCENT', True, [('t200_subscribed_314559_off_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager', 'SubscribedContent-314559Enabled', core.REG_DWORD, 0)]),
    _tb_tweak('Windows Update', 't200_pause_controls_on', 'Güncellemeyi Duraklatma Kontrolünü Göster', 'Windows Update duraklatma kontrolünün kullanıcıya açık kalmasını sağlar.', 'GREEN', True, [('t200_pause_controls_on_1', 'HKLM', r'SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate', 'SetDisablePauseUXAccess', core.REG_DWORD, 0)]),
    _tb_tweak('Windows Update', 't200_active_hours_8_23', 'Aktif Saatleri 08:00–23:00 Yap', 'Windows Update yeniden başlatma aktif saatlerini düzenler.', 'ACCENT_2', False, [('t200_active_hours_8_23_1', 'HKLM', 'SOFTWARE\\Microsoft\\WindowsUpdate\\UX\\Settings', 'ActiveHoursStart', core.REG_DWORD, 8), ('t200_active_hours_8_23_2', 'HKLM', 'SOFTWARE\\Microsoft\\WindowsUpdate\\UX\\Settings', 'ActiveHoursEnd', core.REG_DWORD, 23)]),
    _tb_tweak('Windows Update', 't200_update_notify_download', 'Güncellemeyi İndirmeden Önce Sor', 'Windows Update otomatik indirme yerine kullanıcıya bildirim gösterir.', 'GOLD', False, [('t200_update_notify_download_1', 'HKLM', r'SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU', 'AUOptions', core.REG_DWORD, 2)]),
    _tb_tweak('Windows Update', 't200_update_notifications_normal', 'Güncelleme Bildirimlerini Normal Yap', 'Windows Update bildirim düzeyini normal değere ayarlar.', 'RED', True, [('t200_update_notifications_normal_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate', 'UpdateNotificationLevel', core.REG_DWORD, 0)]),
    _tb_tweak('Windows Update', 't200_defer_feature_30', 'Özellik Güncellemelerini 30 Gün Ertele', 'Büyük Windows özellik güncellemelerini 30 gün erteler.', 'ACCENT', False, [('t200_defer_feature_30_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate', 'DeferFeatureUpdates', core.REG_DWORD, 1), ('t200_defer_feature_30_2', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate', 'DeferFeatureUpdatesPeriodInDays', core.REG_DWORD, 30)]),
    _tb_tweak('Windows Update', 't200_defer_quality_7', 'Kalite Güncellemelerini 7 Gün Ertele', 'Aylık kalite güncellemelerini 7 gün erteler.', 'GREEN', False, [('t200_defer_quality_7_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate', 'DeferQualityUpdates', core.REG_DWORD, 1), ('t200_defer_quality_7_2', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate', 'DeferQualityUpdatesPeriodInDays', core.REG_DWORD, 7)]),
    _tb_tweak('Windows Update', 't200_quality_deadline_7', 'Kalite Güncellemesi Son Tarihini 7 Gün Yap', 'Kalite güncellemesi son tarih politikasını 7 gün yapar.', 'ACCENT_2', False, [('t200_quality_deadline_7_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate', 'ConfigureDeadlineForQualityUpdates', core.REG_DWORD, 7)]),
    _tb_tweak('Windows Update', 't200_feature_deadline_14', 'Özellik Güncellemesi Son Tarihini 14 Gün Yap', 'Özellik güncellemesi son tarih politikasını 14 gün yapar.', 'GOLD', False, [('t200_feature_deadline_14_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate', 'ConfigureDeadlineForFeatureUpdates', core.REG_DWORD, 14)]),
    _tb_tweak('Windows Update', 't200_metered_update_download_off', 'Ölçülü Ağda Güncelleme İndirmeyi Kapat', 'Ölçülü bağlantıda otomatik Windows Update indirmesini kapatır.', 'RED', True, [('t200_metered_update_download_off_1', 'HKLM', 'SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate\\AU', 'AllowAutoWindowsUpdateDownloadOverMeteredNetwork', core.REG_DWORD, 0)]),
    _tb_tweak('Sistem Davranışı', 't200_auto_end_tasks', 'Kapanışta Takılan Uygulamaları Sonlandır', 'Oturum kapanışında yanıt vermeyen kullanıcı uygulamalarını otomatik kapatır.', 'ACCENT', False, [('t200_auto_end_tasks_1', 'HKCU', 'Control Panel\\Desktop', 'AutoEndTasks', core.REG_SZ, '1')]),
    _tb_tweak('Sistem Davranışı', 't200_wait_kill_service_5000', 'Servis Kapanış Beklemesini 5 sn Yap', 'Sistem kapanışında servis bekleme süresini 5 saniyeye ayarlar.', 'GREEN', False, [('t200_wait_kill_service_5000_1', 'HKLM', 'SYSTEM\\CurrentControlSet\\Control', 'WaitToKillServiceTimeout', core.REG_SZ, '5000')]),
    _tb_tweak('Sistem Davranışı', 't200_live_preview_fast', 'Masaüstü Önizlemesini Hızlandır', 'Görev çubuğu masaüstü canlı önizleme gecikmesini azaltır.', 'ACCENT_2', True, [('t200_live_preview_fast_1', 'HKCU', 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced', 'DesktopLivePreviewHoverTime', core.REG_DWORD, 20)]),
    _tb_tweak('Sistem Davranışı', 't200_icon_cache_4096', 'Simge Önbelleğini 4096 Yap', 'Explorer simge önbelleği kapasitesini artırır.', 'GOLD', True, [('t200_icon_cache_4096_1', 'HKLM', 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Explorer', 'MaxCachedIcons', core.REG_SZ, '4096')]),
    _tb_tweak('Sistem Davranışı', 't200_disable_restart_signon', 'Güncelleme Sonrası Otomatik Oturumu Kapat', 'Güncelleme sonrasında otomatik oturum açma davranışını kapatır.', 'RED', True, [('t200_disable_restart_signon_1', 'HKLM', 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System', 'DisableAutomaticRestartSignOn', core.REG_DWORD, 1)]),
    _tb_tweak('Sistem Davranışı', 't200_drag_full_windows_on', 'Pencereleri Taşırken İçeriği Göster', 'Pencere sürüklerken tam pencere içeriğini gösterir.', 'ACCENT', True, [('t200_drag_full_windows_on_1', 'HKCU', 'Control Panel\\Desktop', 'DragFullWindows', core.REG_SZ, '1')]),
    _tb_tweak('Sistem Davranışı', 't200_font_smoothing_on', 'Yazı Tipi Yumuşatmayı Aç', 'Ekran yazılarında font yumuşatmayı etkinleştirir.', 'GREEN', True, [('t200_font_smoothing_on_1', 'HKCU', 'Control Panel\\Desktop', 'FontSmoothing', core.REG_SZ, '2')]),
    _tb_tweak('Sistem Davranışı', 't200_font_smoothing_type', 'ClearType Yumuşatma Türünü Kullan', 'Yazı tipi yumuşatma türünü ClearType olarak ayarlar.', 'ACCENT_2', True, [('t200_font_smoothing_type_1', 'HKCU', 'Control Panel\\Desktop', 'FontSmoothingType', core.REG_DWORD, 2)]),
    _tb_tweak('Sistem Davranışı', 't200_font_smoothing_gamma', 'Font Yumuşatma Gammasını Ayarla', 'Font yumuşatma gamma değerini dengeli seviyeye getirir.', 'GOLD', True, [('t200_font_smoothing_gamma_1', 'HKCU', 'Control Panel\\Desktop', 'FontSmoothingGamma', core.REG_DWORD, 1500)]),
    _tb_tweak('Arama ve Başlat', 't200_search_email_attachments_off', 'E-posta Eklerini Arama Dizininden Çıkar', 'Windows Search e-posta eklerinin içeriklerini dizine eklemeyi kapatır.', 'ACCENT', False, [('t200_search_email_attachments_off_1', 'HKLM', r'SOFTWARE\Policies\Microsoft\Windows\Windows Search', 'PreventIndexingEmailAttachments', core.REG_DWORD, 1)]),
    _tb_tweak('Gizlilik ve Bulut', 't200_subscribed_353696_off', 'Öneri İçeriği 353696 Kapat', 'Windows öneri içeriği kanalını kapatır.', 'GREEN', True, [('t200_subscribed_353696_off_1', 'HKCU', r'Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SubscribedContent-353696Enabled', core.REG_DWORD, 0)]),
])

if len(TB_200_TWEAKS) != 200 or len({item["key"] for item in TB_200_TWEAKS}) != 200:
    raise RuntimeError("T-Booster 200 Tweak listesi tam olarak 200 benzersiz seçenek içermiyor.")

for _tweak in TB_200_TWEAKS:
    if _tweak.get("edits") and _tweak["key"] not in EXTRA_OPTION_GROUPS:
        EXTRA_OPTION_GROUPS[_tweak["key"]] = _tweak["edits"]



TB_PROTECTED_COMMUNICATION_KEYS = {
    "t100_capture_mic_off",
    "t100_background_apps_user_off",
    "t100_background_apps_policy_off",
    "t100_notification_sound_off",
    "t100_toasts_off",
    "t100_perm_webcam",
    "t100_perm_microphone",
    "lock_notifications_off",
    "lock_camera_off",
}

# Display tweaks are available again, but the UI warns that they can cause
# a short black screen while Alt-Tab is used in some exclusive fullscreen games.
TB_PROTECTED_DISPLAY_KEYS = set()


def repair_alt_tab_display(callback) -> dict:
    """Restore Windows defaults that provide faster Alt-Tab transitions."""
    backup = core.BackupStore()
    applied = 0
    failed = []

    edits = [
        (
            "alt_tab_fso_mode_default",
            "HKCU",
            winreg.HKEY_CURRENT_USER,
            r"System\GameConfigStore",
            "GameDVR_FSEBehaviorMode",
            0,
        ),
        (
            "alt_tab_fso_honor_default",
            "HKCU",
            winreg.HKEY_CURRENT_USER,
            r"System\GameConfigStore",
            "GameDVR_HonorUserFSEBehaviorMode",
            0,
        ),
    ]

    for item_id, root_name, root_handle, path, name, value in edits:
        try:
            backup.backup_registry(item_id, root_name, path, name)
            with winreg.CreateKeyEx(root_handle, path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            applied += 1
            callback(f"Alt-Tab görüntü varsayılanı onarıldı: {name}")
        except Exception as exc:
            failed.append(f"{name}: {exc}")
            callback(f"Alt-Tab görüntü ayarı onarılamadı ({name}): {exc}")

    # OverlayTestMode=5 disables MPO. Removing it returns DWM to the driver/Windows default.
    try:
        mpo_path = r"SOFTWARE\Microsoft\Windows\Dwm"
        mpo_name = "OverlayTestMode"
        backup.backup_registry("alt_tab_mpo_default", "HKLM", mpo_path, mpo_name)
        with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, mpo_path, 0, winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, mpo_name)
            except FileNotFoundError:
                pass
        applied += 1
        callback("MPO / DWM görüntü modu Windows varsayılanına döndürüldü.")
    except Exception as exc:
        failed.append(f"OverlayTestMode: {exc}")
        callback(f"MPO varsayılanı onarılamadı: {exc}")

    callback("Alt-Tab siyah ekran koruması tamamlandı. Oyunu yeniden başlatman gerekebilir.")
    return {"applied": applied, "failed": failed}


def repair_communication_features(callback) -> dict:
    """Keep microphone, camera and Windows notifications usable."""
    backup = core.BackupStore()
    edits = [
        (
            "communication_microphone_allow",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone",
            "Value",
            core.REG_SZ,
            "Allow",
        ),
        (
            "communication_webcam_allow",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam",
            "Value",
            core.REG_SZ,
            "Allow",
        ),
        (
            "communication_toasts_allow",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\PushNotifications",
            "ToastEnabled",
            core.REG_DWORD,
            1,
        ),
        (
            "communication_notification_sound_allow",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings",
            "NOC_GLOBAL_SETTING_ALLOW_NOTIFICATION_SOUND",
            core.REG_DWORD,
            1,
        ),
        (
            "communication_notifications_allow",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings",
            "NOC_GLOBAL_SETTING_TOASTS_ENABLED",
            core.REG_DWORD,
            1,
        ),
        (
            "communication_lock_notifications_allow",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings",
            "NOC_GLOBAL_SETTING_ALLOW_TOASTS_ABOVE_LOCK",
            core.REG_DWORD,
            1,
        ),
        (
            "communication_background_apps_user_control",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications",
            "GlobalUserDisabled",
            core.REG_DWORD,
            0,
        ),
        (
            "communication_background_apps_policy_user_control",
            "HKLM",
            r"SOFTWARE\Policies\Microsoft\Windows\AppPrivacy",
            "LetAppsRunInBackground",
            core.REG_DWORD,
            0,
        ),
        (
            "communication_game_dvr_microphone_allow",
            "HKCU",
            r"Software\Microsoft\Windows\CurrentVersion\GameDVR",
            "MicrophoneCaptureEnabled",
            core.REG_DWORD,
            1,
        ),
        (
            "communication_lock_camera_allow",
            "HKLM",
            r"SOFTWARE\Policies\Microsoft\Windows\Personalization",
            "NoLockScreenCamera",
            core.REG_DWORD,
            0,
        ),
    ]
    applied = 0
    for item_id, root, path, name, value_type, value in edits:
        try:
            core.write_registry(
                backup,
                item_id,
                root,
                path,
                name,
                value_type,
                value,
            )
            applied += 1
        except Exception as exc:
            core.log_line(
                f"İletişim özelliği onarımı atlandı ({name}): {exc}"
            )
    core.run_command(
        ["rundll32.exe", "user32.dll,UpdatePerUserSystemParameters"],
        timeout=10,
    )
    callback(
        "Mikrofon, kamera ve Windows bildirimleri korundu/onarım uygulandı."
    )
    return {"applied": applied}


ULTRA_V53_OPTION_KEYS = (
    "ultra_v53_cpu_latency",
    "ultra_v53_storage_latency",
    "ultra_v53_device_performance",
    "ultra_v53_game_gpu",
    "ultra_v53_ethernet_safe",
)


def _powercfg_ac(plan_guid: str, subgroup: str, setting: str, value: int) -> bool:
    response = core.run_command(
        [
            "powercfg.exe",
            "/setacvalueindex",
            plan_guid,
            subgroup,
            setting,
            str(value),
        ],
        timeout=15,
    )
    return getattr(response, "returncode", 1) == 0


def apply_ultra_v53_cpu_latency(callback) -> dict:
    backup = core.BackupStore()
    core.apply_power_plan(backup, callback)
    plan = core.PLAN_GUID
    # PowerCfg aliases are used where Microsoft exposes them. Unsupported
    # aliases/classes are skipped without failing the whole boost.
    settings = (
        ("SUB_PROCESSOR", "LATENCYHINTPERF", 100, "Latency hint performansı %100"),
        ("SUB_PROCESSOR", "LATENCYHINTPERF1", 100, "E-core latency hint performansı %100"),
        ("SUB_PROCESSOR", "LATENCYHINTEPP", 0, "Latency hint EPP 0"),
        ("SUB_PROCESSOR", "LATENCYHINTEPP1", 0, "E-core latency hint EPP 0"),
        ("SUB_PROCESSOR", "LATENCYHINTUNPARK", 100, "Latency hint çekirdek unpark %100"),
        ("SUB_PROCESSOR", "LATENCYHINTUNPARK1", 100, "E-core latency hint unpark %100"),
        ("SUB_PROCESSOR", "PERFINCPOL", 3, "Performans yükseltme politikası: responsiveness"),
        ("SUB_PROCESSOR", "PERFINCPOL1", 3, "E-core yükseltme politikası: responsiveness"),
        ("SUB_PROCESSOR", "PERFDECPOL", 1, "Performans düşürme: kademeli"),
        ("SUB_PROCESSOR", "PERFDECPOL1", 1, "E-core performans düşürme: kademeli"),
        ("SUB_PROCESSOR", "PERFINCTHRESHOLD", 10, "Performans yükseltme eşiği %10"),
        ("SUB_PROCESSOR", "PERFINCTHRESHOLD1", 10, "E-core yükseltme eşiği %10"),
        ("SUB_PROCESSOR", "PERFDECTHRESHOLD", 5, "Performans düşürme eşiği %5"),
        ("SUB_PROCESSOR", "PERFDECTHRESHOLD1", 5, "E-core düşürme eşiği %5"),
        ("SUB_PROCESSOR", "PERFBOOSTPOL", 100, "Boost politikası %100"),
    )
    applied = []
    skipped = []
    for subgroup, setting, value, label in settings:
        if _powercfg_ac(plan, subgroup, setting, value):
            applied.append(label)
        else:
            skipped.append(label)
    core.run_command(["powercfg.exe", "/setactive", plan], timeout=15)
    callback(f"Ultra MAX CPU gecikme ayarları: {len(applied)}/{len(settings)} uygulandı.")
    return {"applied": applied, "skipped": skipped}


def apply_ultra_v53_storage_latency(callback) -> dict:
    backup = core.BackupStore()
    core.apply_power_plan(backup, callback)
    plan = core.PLAN_GUID
    sub_disk = "0012ee47-9041-4b5d-9b77-535fba8b1442"
    settings = (
        # AHCI link power management: Active (no HIPM/DIPM) on AC.
        (sub_disk, "0b2d69d7-a2a1-449c-9680-f91c70521c60", 0, "AHCI bağlantı güç yönetimi Active"),
        # NVMe primary/secondary transition tolerances: 0 ms.
        (sub_disk, "fc95af4d-40e7-4b6d-835a-56d131dbc80e", 0, "NVMe birincil geçiş toleransı 0 ms"),
        (sub_disk, "dbc9e238-6de9-49e3-92cd-8c2b4946b472", 0, "NVMe ikincil geçiş toleransı 0 ms"),
        # Keep idle transitions far away during an AC gaming session.
        (sub_disk, "d639518a-e56d-4345-8af2-b9f32fb26109", 60000, "NVMe birincil idle 60 sn"),
        (sub_disk, "d3d55efd-c1ff-424e-9dc3-441be7833010", 60000, "NVMe ikincil idle 60 sn"),
        (sub_disk, "51dea550-bb38-4bc4-991b-eacf37be5ec8", 100, "NVMe aktif güç seviyesi %100"),
    )
    applied = []
    for subgroup, setting, value, label in settings:
        if _powercfg_ac(plan, subgroup, setting, value):
            applied.append(label)
    # TRIM is safe to request; unsupported storage drivers simply return an error.
    trim = core.run_command(["fsutil.exe", "behavior", "set", "DisableDeleteNotify", "0"], timeout=20)
    if getattr(trim, "returncode", 1) == 0:
        applied.append("SSD TRIM / DeleteNotify açık")
    core.run_command(["powercfg.exe", "/setactive", plan], timeout=15)
    callback(f"Ultra MAX depolama gecikme ayarları: {len(applied)}/7 uygulandı.")
    return {"applied": applied}


def apply_ultra_v53_device_performance(callback) -> dict:
    backup = core.BackupStore()
    core.apply_power_plan(backup, callback)
    # Device Idle Policy = Performance on AC.
    ok = _powercfg_ac(
        core.PLAN_GUID,
        "fea3413e-7e05-4911-9a71-700331f1c294",
        "4faab71a-92e5-4726-b531-224559672d19",
        0,
    )
    core.run_command(["powercfg.exe", "/setactive", core.PLAN_GUID], timeout=15)
    callback("Ultra MAX aygıt idle politikası: " + ("Performans" if ok else "desteklenmedi/atlandı"))
    return {"applied": int(ok)}


def apply_ultra_v53_game_gpu(exe_path: str, callback) -> dict:
    path = Path(exe_path)
    if not path.is_file() or path.suffix.lower() != ".exe":
        callback("Ultra MAX oyun hedefi: Oyun EXE seçilmedi, oyun-bazlı adımlar atlandı.")
        return {"applied": 0, "reason": "oyun_exe_yok"}

    backup = core.BackupStore()
    # Same value Windows Graphics Settings uses for High performance.
    core.write_registry(
        backup,
        "ultra_v53_game_gpu_" + re.sub(r"[^A-Za-z0-9]", "_", path.name)[:40],
        "HKCU",
        r"Software\Microsoft\DirectX\UserGpuPreferences",
        str(path),
        core.REG_SZ,
        "GpuPreference=2;",
    )
    applied = 1
    callback("Seçilen oyun Windows Yüksek Performanslı GPU tercihine bağlandı.")

    # If already running, raise only that game's process priority for this session.
    safe_stem = path.stem.replace("'", "''")
    ps = (
        f"$p=Get-Process -Name '{safe_stem}' -ErrorAction SilentlyContinue; "
        "if($p){foreach($x in $p){try{$x.PriorityClass='High'}catch{}}; exit 0}else{exit 3}"
    )
    response = core.run_command(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", ps],
        timeout=15,
    )
    if getattr(response, "returncode", 1) == 0:
        callback("Çalışan oyun işlemi bu oturum için Yüksek önceliğe alındı.")
        applied += 1
    else:
        callback("Oyun henüz çalışmıyor; işlem önceliği adımı oyun başlatıcıya bırakıldı.")
    return {"applied": applied, "exe": str(path)}


def apply_ultra_v53_ethernet(callback) -> dict:
    try:
        result = v49tools.apply_ethernet_low_latency(False, callback)
        return {"applied": 2, "result": result}
    except Exception as exc:
        callback("Ultra MAX Ethernet adımı atlandı: " + str(exc))
        return {"applied": 0, "error": str(exc)}


def apply_ultra_v53_extensions(game_exe: str, callback) -> dict:
    result = {
        "cpu": apply_ultra_v53_cpu_latency(callback),
        "storage": apply_ultra_v53_storage_latency(callback),
        "device": apply_ultra_v53_device_performance(callback),
        "game": apply_ultra_v53_game_gpu(game_exe, callback),
        "ethernet": apply_ultra_v53_ethernet(callback),
    }
    total = 0
    for value in result.values():
        if isinstance(value, dict):
            applied = value.get("applied", 0)
            total += len(applied) if isinstance(applied, list) else int(applied or 0)
    result["total_applied"] = total
    callback(f"Ultra MAX gelişmiş katmanı tamamlandı: {total} ek adım uygulandı.")
    return result


def _auto_game_exe_for_performance() -> str:
    """Return the best detected game EXE for per-game GPU preference."""
    try:
        games = detect_installed_games()
    except Exception:
        return ""
    running = [item for item in games if item.get("running") and item.get("path")]
    found = [item for item in games if item.get("found") and item.get("path")]
    for item in (running or found):
        path = Path(str(item.get("path") or ""))
        if path.is_file() and path.suffix.casefold() == ".exe":
            return str(path)
    return ""


def apply_real_fps_performance_bundle(game_exe: str, callback, progress_callback=None) -> dict:
    """Apply measurable and reversible performance settings."""
    callback("Gerçek FPS Modu başlatıldı: güvenli performans adımları uygulanıyor…")
    result = {
        "base": {},
        "safe_options": {},
        "advanced": {},
        "vendor": {},
        "analysis": {},
        "warnings": [],
    }

    result["base"] = core.apply_boost(callback, progress_callback)

    safe_keys = [
        "game_mode",
        "game_dvr_off",
        "power_throttle_off",
        "mouse_accel_off",
        "hpet_cleanup",
        "msi_mode",
        "ultra_mmcss_safe",
        "trim_enable",
        "nvme_ac_performance",
    ]
    result["safe_options"] = apply_selected_options(safe_keys, callback)

    target_exe = str(game_exe or "").strip()
    if not Path(target_exe).is_file():
        target_exe = _auto_game_exe_for_performance()
        if target_exe:
            callback("Oyun otomatik algılandı: " + Path(target_exe).name)
        else:
            callback("Oyun EXE bulunamadı; oyun-bazlı GPU tercihi atlandı.")
    result["game_exe"] = target_exe
    result["advanced"] = apply_ultra_v53_extensions(target_exe, callback)

    detected = driver_hardware_info()
    vendors = list(detected.get("gpu_vendors") or []) if detected.get("ok") else []
    result["gpu_vendors"] = vendors

    if "intel" in vendors:
        try:
            result["vendor"]["intel"] = apply_intel_max_performance(callback)
        except Exception as exc:
            result["warnings"].append("Intel: " + str(exc))
            callback("Intel performans adımı atlandı: " + str(exc))

    if "nvidia" in vendors:
        try:
            npi = find_nvidia_profile_inspector()
            if npi:
                result["vendor"]["nvidia"] = apply_nvidia_max_performance(
                    callback,
                    allow_download=False,
                )
            else:
                result["warnings"].append(
                    "NVIDIA Profile Inspector bulunamadı; NVIDIA global profili atlandı."
                )
                callback("NVIDIA sürücü profili ayrı NVIDIA düğmesinden uygulanabilir.")
        except Exception as exc:
            result["warnings"].append("NVIDIA: " + str(exc))
            callback("NVIDIA profil adımı atlandı: " + str(exc))

    if "amd" in vendors:
        result["vendor"]["amd"] = {"applied": True, "safe_windows_profile": True}
        callback(
            "AMD kart algılandı: güvenli Windows/GPU profili uygulandı; "
            "overclock ve test edilmemiş sürücü Registry ayarları uygulanmadı."
        )

    try:
        monitors = collect_monitor_info()
        games = detect_installed_games()
        xmp = memory_profile_info()
        checks = collect_one_click_checks(monitors, games, xmp)
        result["analysis"] = {
            "monitors": monitors,
            "games": games,
            "xmp": xmp,
            "checks": checks,
        }
        bad_count = sum(1 for item in checks if item.get("level") == "bad")
        warning_count = sum(1 for item in checks if item.get("level") == "warning")
        callback(
            f"Sistem kontrolü tamamlandı: {bad_count} kritik, {warning_count} uyarı."
        )
    except Exception as exc:
        result["warnings"].append("Analiz: " + str(exc))
        callback("Performans sonrası sistem analizi kısmen atlandı: " + str(exc))

    result["hags_policy"] = "Mevcut durum korundu; oyuna göre A/B testi önerilir."
    callback("HAGS, MPO ve tam ekran zorlamaları sistemden sisteme değiştiği için korunmuştur.")
    callback("Gerçek FPS Modu tamamlandı. Yedekli değişiklikler Geri Al ile döndürülebilir.")
    return result


def apply_selected_options(option_ids: list[str], callback) -> dict:
    backup = core.BackupStore()
    result = {"applied": 0, "msi": 0, "xbox": 0, "hpet": 0}
    callback("Seçili V4 panel ayarları uygulanıyor...")
    if "fullscreen_opt_off" in option_ids or "mpo_off" in option_ids:
        callback("Uyarı: Bu görüntü ayarları bazı oyunlarda Alt-Tab yaparken kısa süreli siyah ekrana sebep olabilir.")
    for option_id in option_ids:
        if option_id in TB_PROTECTED_COMMUNICATION_KEYS:
            callback("Korunan iletişim ayarı atlandı: " + option_id)
            continue
        if option_id in ULTRA_V53_OPTION_KEYS:
            # Applied together after the core boost so power, network and game steps stay coordinated.
            continue
        if option_id == "hpet_cleanup":
            core.remove_forced_timer_overrides(backup, callback)
            result["hpet"] += 1
            result["applied"] += 1
            continue
        if option_id == "msi_mode":
            result["msi"] += core.enable_supported_gpu_msi(backup, callback)
            result["applied"] += 1
            continue
        if option_id == "xbox_cleanup":
            result["xbox"] += core.disable_xbox_services(callback)
            result["xbox"] += core.remove_xbox_apps(callback)
            result["applied"] += 1
            continue
        if option_id == "trim_enable":
            backup.backup_registry(
                "storage_trim_ntfs",
                "HKLM",
                r"SYSTEM\CurrentControlSet\Control\FileSystem",
                "NtfsDisableDeleteNotify",
            )
            response = core.run_command(
                [
                    "fsutil.exe",
                    "behavior",
                    "set",
                    "DisableDeleteNotify",
                    "0",
                ],
                timeout=20,
            )
            if getattr(response, "returncode", 1) == 0:
                callback("SSD TRIM / DeleteNotify etkinleştirildi.")
            else:
                callback("TRIM ayarı uygulanamadı; sürücü desteği kontrol edilmeli.")
            result["applied"] += 1
            continue

        if option_id == "nvme_ac_performance":
            core.apply_power_plan(backup, callback)
            subgroup_disk = "0012ee47-9041-4b5d-9b77-535fba8b1442"
            settings = (
                # Primary / secondary transition latency tolerance: AC = 0 ms.
                ("fc95af4d-40e7-4b6d-835a-56d131dbc80e", 0),
                ("dbc9e238-6de9-49e3-92cd-8c2b4946b472", 0),
                # Maximum active NVMe power level: 100%.
                ("51dea550-bb38-4bc4-991b-eacf37be5ec8", 100),
            )
            applied = 0
            for setting_guid, value in settings:
                response = core.run_command(
                    [
                        "powercfg.exe",
                        "/setacvalueindex",
                        core.PLAN_GUID,
                        subgroup_disk,
                        setting_guid,
                        str(value),
                    ],
                    timeout=15,
                )
                if getattr(response, "returncode", 1) == 0:
                    applied += 1
            core.run_command(
                ["powercfg.exe", "/setactive", core.PLAN_GUID],
                timeout=15,
            )
            callback(
                f"NVMe AC performans ayarları uygulandı: {applied}/3."
            )
            result["applied"] += 1
            continue

        if option_id == "ntfs_memoryusage_2":
            backup.backup_registry(
                "storage_ntfs_memoryusage",
                "HKLM",
                r"SYSTEM\CurrentControlSet\Control\FileSystem",
                "NtfsMemoryUsage",
            )
            response = core.run_command(
                [
                    "fsutil.exe",
                    "behavior",
                    "set",
                    "memoryusage",
                    "2",
                ],
                timeout=20,
            )
            if getattr(response, "returncode", 1) == 0:
                callback(
                    "Deneysel NTFS memoryusage=2 uygulandı; yeniden başlatma gerekir."
                )
            else:
                callback("NTFS memoryusage=2 uygulanamadı.")
            result["applied"] += 1
            continue

        if option_id == "ultra_cs2_session_priority":
            response = core.run_command(
                [
                    "powershell.exe",
                    "-NoLogo",
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    "$p = Get-Process cs2 -ErrorAction SilentlyContinue; "
                    "if ($p) { $p.PriorityClass = 'High'; exit 0 } "
                    "else { exit 3 }",
                ],
                timeout=12,
            )
            if getattr(response, "returncode", 1) == 0:
                callback("CS2 bu oturum için Yüksek işlem önceliğine alındı.")
            else:
                callback("CS2 çalışmıyor; oturumluk yüksek öncelik adımı atlandı.")
            result["applied"] += 1
            continue
        edits = EXTRA_OPTION_GROUPS.get(option_id, [])
        if not edits:
            continue
        for item_id, root, path, name, value_type, value in edits:
            try:
                core.write_registry(backup, item_id, root, path, name, value_type, value)
            except Exception as exc:
                core.log_line(f"V4 panel ayarı atlandı ({option_id}/{name}): {exc}")
        result["applied"] += 1
    core.run_command(["rundll32.exe", "user32.dll,UpdatePerUserSystemParameters"], timeout=10)
    callback(f"V4 panel ayarları tamamlandı: {result['applied']} seçenek.")
    return result


# ---------------------------------------------------------------------------
# Monitor, automatic game detection and one-click system scan
# ---------------------------------------------------------------------------

class _POINTL(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _DEVMODE_DISPLAY(ctypes.Structure):
    _fields_ = [
        ("dmPosition", _POINTL),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
    ]


class _DEVMODE_UNION(ctypes.Union):
    _fields_ = [("display", _DEVMODE_DISPLAY), ("printer", ctypes.c_byte * 16)]


class _DEVMODEW(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("u", _DEVMODE_UNION),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


class _DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


def collect_monitor_info() -> list[dict]:
    """Read active resolution/current Hz and the highest driver-listed Hz."""
    if os.name != "nt":
        return []
    user32 = ctypes.windll.user32
    enum_current = -1
    attached = 0x00000001
    monitors = []
    adapter_index = 0
    while True:
        adapter = _DISPLAY_DEVICEW()
        adapter.cb = ctypes.sizeof(_DISPLAY_DEVICEW)
        if not user32.EnumDisplayDevicesW(None, adapter_index, ctypes.byref(adapter), 0):
            break
        adapter_index += 1
        if not (adapter.StateFlags & attached):
            continue
        current = _DEVMODEW()
        current.dmSize = ctypes.sizeof(_DEVMODEW)
        if not user32.EnumDisplaySettingsW(adapter.DeviceName, enum_current, ctypes.byref(current)):
            continue
        width = int(current.dmPelsWidth or 0)
        height = int(current.dmPelsHeight or 0)
        current_hz = int(current.dmDisplayFrequency or 0)
        if current_hz <= 1:
            current_hz = 0
        max_same = current_hz
        max_overall = current_hz
        mode_index = 0
        while mode_index < 4096:
            mode = _DEVMODEW()
            mode.dmSize = ctypes.sizeof(_DEVMODEW)
            if not user32.EnumDisplaySettingsW(adapter.DeviceName, mode_index, ctypes.byref(mode)):
                break
            mode_index += 1
            hz = int(mode.dmDisplayFrequency or 0)
            if hz <= 1 or hz > 1000:
                continue
            max_overall = max(max_overall, hz)
            if int(mode.dmPelsWidth) == width and int(mode.dmPelsHeight) == height:
                max_same = max(max_same, hz)
        friendly = str(adapter.DeviceString or adapter.DeviceName).strip()
        monitor_device = _DISPLAY_DEVICEW()
        monitor_device.cb = ctypes.sizeof(_DISPLAY_DEVICEW)
        if user32.EnumDisplayDevicesW(adapter.DeviceName, 0, ctypes.byref(monitor_device), 0):
            candidate = str(monitor_device.DeviceString or "").strip()
            if candidate and candidate.casefold() not in ("generic pnp monitor", "genel pnp monitör"):
                friendly = candidate
        max_warning = max_same or max_overall
        monitors.append({
            "device": str(adapter.DeviceName),
            "name": friendly or f"Monitör {len(monitors) + 1}",
            "width": width,
            "height": height,
            "current_hz": current_hz,
            "max_hz": max_same,
            "max_overall_hz": max_overall,
            "underclocked": bool(current_hz and max_warning and current_hz + 2 < max_warning),
        })
    return monitors


def _first_existing_file(candidates) -> Path | None:
    for raw in candidates:
        if not raw:
            continue
        try:
            candidate = Path(os.path.expandvars(str(raw))).expanduser()
            if candidate.is_file():
                return candidate.resolve()
        except Exception:
            continue
    return None


def _running_game_paths() -> dict[str, str]:
    result = {}
    if not psutil:
        return result
    try:
        for proc in psutil.process_iter(["name", "exe", "cmdline"]):
            try:
                name = str(proc.info.get("name") or "").casefold()
                exe = str(proc.info.get("exe") or "")
                cmd = " ".join(str(v) for v in (proc.info.get("cmdline") or [])).casefold()
                if name == "robloxplayerbeta.exe":
                    result["roblox"] = exe
                elif name in ("valorant-win64-shipping.exe", "valorant.exe"):
                    result["valorant"] = exe
                elif name == "cs2.exe":
                    result["cs2"] = exe
                elif name.startswith("fortniteclient-win64-shipping"):
                    result["fortnite"] = exe
                elif name in ("minecraft.exe", "minecraftlauncher.exe") or (name in ("java.exe", "javaw.exe") and "minecraft" in cmd):
                    result.setdefault("minecraft", exe)
            except Exception:
                continue
    except Exception:
        pass
    return result


def _steam_library_paths() -> list[Path]:
    roots = []
    candidates = [
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Steam",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Steam",
    ]
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            value, _ = winreg.QueryValueEx(key, "SteamPath")
            candidates.insert(0, Path(str(value)))
    except Exception:
        pass
    for root in candidates:
        if root.exists() and root not in roots:
            roots.append(root)
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if not vdf.is_file():
            continue
        try:
            data = vdf.read_text(encoding="utf-8", errors="ignore")
            for match in re.finditer(r'"path"\s+"([^"]+)"', data, flags=re.I):
                lib = Path(match.group(1).replace("\\\\", "\\"))
                if lib.exists() and lib not in roots:
                    roots.append(lib)
        except Exception:
            pass
    return roots


def _riot_valorant_paths() -> tuple[Path | None, Path | None]:
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    program_data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    roots = []
    riot_json = program_data / "Riot Games" / "RiotClientInstalls.json"
    if riot_json.is_file():
        try:
            raw = json.loads(riot_json.read_text(encoding="utf-8", errors="ignore"))
            mapping = raw.get("associated_client") or {}
            if isinstance(mapping, dict):
                for game_path in mapping.keys():
                    if "valorant" in str(game_path).casefold():
                        p = Path(str(game_path).replace("/", os.sep))
                        roots.append(p.parent if p.suffix else p)
        except Exception:
            pass
    for drive in ("C", "D", "E", "F"):
        roots.append(Path(f"{drive}:\\Riot Games\\VALORANT\\live"))
    roots.extend([
        local / "Riot Games" / "VALORANT" / "live",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Riot Games" / "VALORANT" / "live",
    ])
    for root in roots:
        try:
            if root.name.casefold() != "live" and (root / "live").exists():
                root = root / "live"
            launch = _first_existing_file([root / "VALORANT.exe"])
            profile = _first_existing_file([
                root / "ShooterGame" / "Binaries" / "Win64" / "VALORANT-Win64-Shipping.exe",
                launch,
            ])
            if profile or launch:
                return profile, launch or profile
        except Exception:
            continue
    return None, None


def _epic_fortnite_path() -> Path | None:
    manifest_root = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    if manifest_root.is_dir():
        for item in manifest_root.glob("*.item"):
            try:
                raw = json.loads(item.read_text(encoding="utf-8", errors="ignore"))
                identity = " ".join(str(raw.get(k) or "") for k in ("DisplayName", "AppName", "CatalogItemId")).casefold()
                if "fortnite" not in identity:
                    continue
                root = Path(str(raw.get("InstallLocation") or ""))
                candidate = _first_existing_file([
                    root / str(raw.get("LaunchExecutable") or ""),
                    root / "FortniteGame" / "Binaries" / "Win64" / "FortniteClient-Win64-Shipping.exe",
                ])
                if candidate:
                    return candidate
            except Exception:
                continue
    for drive in ("C", "D", "E", "F"):
        candidate = _first_existing_file([
            Path(f"{drive}:\\Program Files\\Epic Games\\Fortnite\\FortniteGame\\Binaries\\Win64\\FortniteClient-Win64-Shipping.exe"),
            Path(f"{drive}:\\Epic Games\\Fortnite\\FortniteGame\\Binaries\\Win64\\FortniteClient-Win64-Shipping.exe"),
        ])
        if candidate:
            return candidate
    return None


def detect_installed_games() -> list[dict]:
    running = _running_game_paths()
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    appdata = Path(os.environ.get("APPDATA", ""))
    program_files = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
    program_files_x86 = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))

    roblox_candidates = []
    versions = local / "Roblox" / "Versions"
    if versions.is_dir():
        try:
            roblox_candidates = sorted(versions.glob("version-*/RobloxPlayerBeta.exe"), key=lambda p: p.stat().st_mtime, reverse=True)
        except Exception:
            roblox_candidates = list(versions.glob("version-*/RobloxPlayerBeta.exe"))
    roblox = _first_existing_file([running.get("roblox"), *roblox_candidates])

    valorant_profile, valorant_launch = _riot_valorant_paths()
    if running.get("valorant"):
        valorant_profile = _first_existing_file([running.get("valorant")]) or valorant_profile

    cs2 = _first_existing_file([running.get("cs2")])
    if not cs2:
        for library in _steam_library_paths():
            cs2 = _first_existing_file([library / "steamapps" / "common" / "Counter-Strike Global Offensive" / "game" / "bin" / "win64" / "cs2.exe"])
            if cs2:
                break

    minecraft = _first_existing_file([
        running.get("minecraft"),
        program_files_x86 / "Minecraft Launcher" / "MinecraftLauncher.exe",
        program_files / "Minecraft Launcher" / "MinecraftLauncher.exe",
        local / "Programs" / "Minecraft Launcher" / "MinecraftLauncher.exe",
        appdata / ".minecraft" / "TLauncher.exe",
        Path.home() / "Desktop" / "TLauncher.exe",
    ])

    fortnite = _first_existing_file([running.get("fortnite")]) or _epic_fortnite_path()

    definitions = [
        ("roblox", "Roblox", "R", "ACCENT_2", roblox, roblox, "file"),
        ("valorant", "Valorant", "V", "RED", valorant_profile, valorant_launch or valorant_profile, "file"),
        ("cs2", "Counter-Strike 2", "CS2", "GOLD", cs2, "steam://rungameid/730", "uri"),
        ("minecraft", "Minecraft", "MC", "GREEN", minecraft, minecraft, "file"),
        ("fortnite", "Fortnite", "F", "ACCENT", fortnite, "com.epicgames.launcher://apps/Fortnite?action=launch&silent=true", "uri"),
    ]
    results = []
    for game_id, name, icon, accent, profile, launch, launch_kind in definitions:
        results.append({
            "id": game_id,
            "name": name,
            "icon": icon,
            "accent": accent,
            "found": bool(profile),
            "running": game_id in running,
            "path": str(profile) if profile else "",
            "launch_target": str(launch) if launch else "",
            "launch_kind": launch_kind,
        })
    return results


def _read_active_power_plan() -> dict:
    output = run_text_command(["powercfg.exe", "/getactivescheme"], timeout=6)
    name_match = re.search(r"\(([^)]+)\)", output)
    return {"raw": output, "name": name_match.group(1).strip() if name_match else (output.strip() or "Okunamadı")}


def _trim_status() -> dict:
    output = run_text_command(["fsutil.exe", "behavior", "query", "DisableDeleteNotify"], timeout=8)
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    line = next((item for item in lines if "NTFS" in item.upper()), lines[0] if lines else "")
    return {
        "enabled": bool(re.search(r"=\s*0(?:\s|$)", line)),
        "disabled": bool(re.search(r"=\s*1(?:\s|$)", line)),
        "raw": line or "Okunamadı",
    }


def _display_driver_info() -> list[dict]:
    script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$items = @(Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceClass -eq 'DISPLAY' } | ForEach-Object {
    [PSCustomObject]@{
        Name = $_.DeviceName
        Version = $_.DriverVersion
        Manufacturer = $_.Manufacturer
        Date = if ($_.DriverDate) { $_.DriverDate.ToString('yyyy-MM-dd') } else { '' }
    }
})
$items | ConvertTo-Json -Depth 4 -Compress
"""
    raw = run_powershell_json(script, timeout=15)
    if raw is None:
        return []
    return raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])


def _gpu_preference_for_exe(exe_path: str) -> int | None:
    if not exe_path:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\DirectX\UserGpuPreferences") as key:
            value, _ = winreg.QueryValueEx(key, str(exe_path))
        match = re.search(r"GpuPreference\s*=\s*([012])", str(value), flags=re.I)
        return int(match.group(1)) if match else None
    except Exception:
        return None


def collect_one_click_checks(monitors: list[dict], games: list[dict], xmp: dict | None = None) -> list[dict]:
    checks = []
    xmp = xmp or memory_profile_info()
    if xmp.get("ok"):
        configured = int(xmp.get("configured_mhz") or 0)
        rated = int(xmp.get("rated_mhz") or 0)
        if xmp.get("mixed"):
            checks.append({"level": "warning", "title": "RAM / XMP", "detail": "Karışık RAM modülleri algılandı; XMP/DOCP kararlılığı BIOS'tan doğrulanmalı."})
        elif rated >= 2800 and configured and configured + 200 < rated:
            checks.append({"level": "bad", "title": "RAM / XMP", "detail": f"RAM {configured} MHz çalışıyor, modül {rated} MHz bildiriyor. XMP/DOCP kapalı veya hız düşürülmüş olabilir."})
        elif configured >= 2800:
            checks.append({"level": "good", "title": "RAM / XMP", "detail": f"RAM {configured} MHz çalışıyor; yüksek bellek profili etkin görünüyor."})
        else:
            checks.append({"level": "warning", "title": "RAM / XMP", "detail": f"RAM hızı {configured or 'okunamadı'} MHz. XMP/DOCP durumu BIOS'tan kesin doğrulanır."})
    else:
        checks.append({"level": "unknown", "title": "RAM / XMP", "detail": xmp.get("error", "RAM profili okunamadı.")})

    if not monitors:
        checks.append({"level": "unknown", "title": "Monitör yenileme hızı", "detail": "Aktif monitör modu okunamadı."})
    else:
        low = [m for m in monitors if m.get("underclocked")]
        if low:
            detail = "; ".join(f"{m.get('name')}: {m.get('current_hz') or '?'} Hz kullanılıyor, {m.get('max_hz') or '?'} Hz destekleniyor" for m in low)
            checks.append({"level": "bad", "title": "Monitör yanlış Hz", "detail": detail})
        else:
            detail = "; ".join(f"{m.get('name')}: {m.get('width')}×{m.get('height')} @ {m.get('current_hz') or '?'} Hz" for m in monitors)
            checks.append({"level": "good", "title": "Monitör yenileme hızı", "detail": detail})

    disk_warnings = []
    roots = []
    if os.name == "nt":
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        roots = [f"{chr(65 + i)}:\\" for i in range(26) if mask & (1 << i)]
    else:
        roots = [str(Path.home().anchor or "/")]
    for root in roots:
        try:
            drive_type = ctypes.windll.kernel32.GetDriveTypeW(root) if os.name == "nt" else 3
            if drive_type != 3:
                continue
            total, used, free = shutil.disk_usage(root)
            percent = used * 100 / total if total else 0
            if percent >= 90:
                disk_warnings.append(("bad", f"{root} %{percent:.0f} dolu ({free / (1024**3):.1f} GB boş)"))
            elif percent >= 80:
                disk_warnings.append(("warning", f"{root} %{percent:.0f} dolu ({free / (1024**3):.1f} GB boş)"))
        except Exception:
            continue
    if disk_warnings:
        level = "bad" if any(item[0] == "bad" for item in disk_warnings) else "warning"
        checks.append({"level": level, "title": "Disk doluluk oranı", "detail": "; ".join(item[1] for item in disk_warnings)})
    else:
        checks.append({"level": "good", "title": "Disk doluluk oranı", "detail": "Sabit disklerde kritik doluluk algılanmadı."})

    trim = _trim_status()
    if trim["enabled"]:
        checks.append({"level": "good", "title": "SSD TRIM", "detail": "NTFS DisableDeleteNotify = 0; TRIM açık."})
    elif trim["disabled"]:
        checks.append({"level": "bad", "title": "SSD TRIM", "detail": "NTFS DisableDeleteNotify = 1; TRIM kapalı."})
    else:
        checks.append({"level": "unknown", "title": "SSD TRIM", "detail": "TRIM durumu okunamadı: " + trim["raw"]})

    power = _read_active_power_plan()
    low_name = power["name"].casefold()
    if any(token in low_name for token in ("power saver", "güç tasarrufu")):
        checks.append({"level": "bad", "title": "Güç planı", "detail": f"Aktif plan: {power['name']}. Oyun için uygun değil."})
    elif any(token in low_name for token in ("balanced", "dengeli")):
        checks.append({"level": "warning", "title": "Güç planı", "detail": f"Aktif plan: {power['name']}. T-Booster veya Yüksek Performans planı tercih edilebilir."})
    elif power["name"] == "Okunamadı":
        checks.append({"level": "unknown", "title": "Güç planı", "detail": "Aktif güç planı okunamadı."})
    else:
        checks.append({"level": "good", "title": "Güç planı", "detail": f"Aktif plan: {power['name']}"})

    drivers = _display_driver_info()
    if drivers:
        level = "good"
        details = []
        today = dt.date.today()
        for driver in drivers:
            date_text = str(driver.get("Date") or "")
            age_days = None
            try:
                age_days = (today - dt.datetime.strptime(date_text, "%Y-%m-%d").date()).days
            except Exception:
                pass
            if age_days is not None and age_days > 730:
                level = "bad"
            elif age_days is not None and age_days > 365 and level != "bad":
                level = "warning"
            suffix = f" • {age_days} gün önce" if age_days is not None else ""
            details.append(f"{driver.get('Name') or 'GPU'} • {driver.get('Version') or '?'} • {date_text or 'tarih yok'}{suffix}")
        checks.append({"level": level, "title": "Ekran kartı sürücüsü", "detail": "; ".join(details)})
    else:
        checks.append({"level": "unknown", "title": "Ekran kartı sürücüsü", "detail": "Sürücü tarihi okunamadı."})

    hw = driver_hardware_info()
    gpu_names = [str(name) for name in (hw.get("gpu_names") or [])]
    combined = " ".join(gpu_names).casefold()
    has_integrated = "intel" in combined or "radeon(tm) graphics" in combined or "vega" in combined
    has_discrete = any(token in combined for token in ("nvidia", "geforce", "rtx", "gtx", "radeon rx"))
    found_games = [g for g in games if g.get("found") and g.get("path")]
    if has_integrated and has_discrete and found_games:
        power_saving = []
        missing = []
        for game in found_games:
            pref = _gpu_preference_for_exe(str(game.get("path") or ""))
            if pref == 1:
                power_saving.append(game["name"])
            elif pref != 2:
                missing.append(game["name"])
        if power_saving:
            checks.append({"level": "bad", "title": "Oyun GPU tercihi", "detail": "Dahili / güç tasarruflu GPU'ya ayarlı: " + ", ".join(power_saving)})
        elif missing:
            running_missing = [g["name"] for g in found_games if g.get("running") and g["name"] in missing]
            if running_missing:
                checks.append({"level": "bad", "title": "Oyun GPU tercihi", "detail": "Çalışan oyunlarda yüksek performans GPU tercihi yok; dahili GPU'ya düşebilir: " + ", ".join(running_missing)})
            else:
                checks.append({"level": "warning", "title": "Oyun GPU tercihi", "detail": "Yüksek performans GPU tercihi tanımlı değil: " + ", ".join(missing)})
        else:
            checks.append({"level": "good", "title": "Oyun GPU tercihi", "detail": "Algılanan oyunlar yüksek performans GPU'ya ayarlı."})
    elif found_games:
        checks.append({"level": "good", "title": "Oyun GPU tercihi", "detail": "Hibrit GPU riski algılanmadı veya sistemde tek GPU sınıfı bulunuyor."})
    else:
        checks.append({"level": "unknown", "title": "Oyun GPU tercihi", "detail": "Kontrol edilecek kurulu oyun EXE'si bulunamadı."})
    return checks

# ---------------------------------------------------------------------------
# Antialiased (supersampled) UI shapes. Tk canvas primitives are not antialiased,
# so rounded shapes are rendered with Pillow at 4x and scaled down.
# ---------------------------------------------------------------------------


def _aa_ready():
    return Image is not None and ImageTk is not None and ImageDraw is not None and ImageFilter is not None


def _tk_rgb(widget, color):
    if not color:
        return None
    text = str(color)
    if len(text) == 7 and text[0] == "#":
        try:
            return (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
        except ValueError:
            pass
    r, g, b = widget.winfo_rgb(text)
    return (r // 257, g // 257, b // 257)


def _mix_rgb(a, b, t):
    return tuple(int(round(a[k] * (1.0 - t) + b[k] * t)) for k in range(3))


def _render_toggle(background, accent, off, border, position, hover, width, height):
    """Render a DPI-sized pill with smooth subpixel edges using Tk's built-in PPM format."""
    scale = height / 38
    middle = height / 2
    pill_radius = 14 * scale
    left = 18 * scale
    right = width - left
    thumb_x = left + (right - left) * position
    thumb_radius = (11.4 if hover else 10.8) * scale
    track = _mix_rgb(_mix_rgb(off, border, 0.20), accent, position)
    edge = _mix_rgb(_mix_rgb(border, (141, 173, 216), 0.40), (128, 187, 255), position)
    highlight = 0.30 if hover else 0.23

    pixels = bytearray()
    for y in range(height):
        dy = y + 0.5 - middle
        light = max(0, min(1, (pill_radius - dy) / (2 * pill_radius)))
        track_row = _mix_rgb(track, (220, 238, 255), light * highlight)
        thumb_row = _mix_rgb((224, 236, 253), (255, 255, 255), light)
        for x in range(width):
            px = x + 0.5
            pill_distance = math.hypot(max(left - px, px - right, 0), dy) - pill_radius
            color = _paint_edge(background, edge, pill_distance)
            color = _paint_edge(color, track_row, pill_distance + 0.9 * scale)
            if pill_distance < 0:
                shadow_distance = math.hypot(px - thumb_x, dy - 1.4 * scale) - thumb_radius
                color = _paint_edge(color, _mix_rgb(track_row, (9, 29, 59), 0.27), shadow_distance)
                thumb_distance = math.hypot(px - thumb_x, dy) - thumb_radius
                color = _paint_edge(color, thumb_row, thumb_distance)
            pixels.extend(color)
    return f"P6\n{width} {height}\n255\n".encode("ascii") + pixels


def _render_theme_selector(width, height, active_half, background, track, accent):
    middle = height / 2
    half = width / 2
    inset = max(1, height / 36)
    radius = middle - inset
    active_radius = radius - 2 * inset
    active_left = active_half * half + middle
    active_right = (active_half + 1) * half - middle
    pixels = bytearray()
    for y in range(height):
        dy = y + 0.5 - middle
        for x in range(width):
            px = x + 0.5
            outer_distance = math.hypot(max(middle - px, px - (width - middle), 0), dy) - radius
            active_distance = math.hypot(max(active_left - px, px - active_right, 0), dy) - active_radius
            color = _paint_edge(background, accent, outer_distance)
            color = _paint_edge(color, track, outer_distance + inset)
            pixels.extend(_paint_edge(color, accent, active_distance))
    return f"P6\n{width} {height}\n255\n".encode("ascii") + pixels


def _render_header_backdrop(width, height, bg, panel, orbs, strength=0.30, line=None):
    """Vertical gradient + soft blurred colour orbs (no hard banding)."""
    column = Image.new("RGB", (1, height))
    for y in range(height):
        amount = min(1.0, y / max(1, height - 1)) * 0.82
        column.putpixel((0, y), _mix_rgb(bg, panel, amount))
    img = column.resize((width, height), Image.NEAREST).convert("RGBA")
    for x, y, radius, color in orbs:
        mask = Image.new("L", (width, height), 0)
        r = radius * 1.15
        ImageDraw.Draw(mask).ellipse((x - r, y - r, x + r, y + r), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(radius * 0.55)).point(lambda v: int(v * strength))
        layer = Image.new("RGBA", (width, height), tuple(color) + (0,))
        layer.putalpha(mask)
        img.alpha_composite(layer)
    if line:
        c_mid, c_edge = line
        strip = Image.new("RGBA", (width, height), tuple(c_mid) + (0,))
        sdraw = ImageDraw.Draw(strip)
        for x in range(width):
            edge = abs((x / max(1, width - 1)) * 2 - 1)
            sdraw.line((x, height - 3, x, height - 2), fill=tuple(_mix_rgb(c_mid, c_edge, edge)) + (255,))
        halo = strip.filter(ImageFilter.GaussianBlur(4))
        halo.putalpha(halo.getchannel("A").point(lambda v: int(v * 0.9)))
        img.alpha_composite(halo)
        img.alpha_composite(strip)
    return img


def _load_ui_font(size):
    if ImageFont is None:
        return None
    for name in ("seguibl.ttf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return None


def _render_neon_text(text, size, color, glow, glow2=None, strength=1.0, pad=16, ss=2):
    """Glowing neon-sign text. Returns (RGBA image, pad) or None when no font is available."""
    font = _load_ui_font(size * ss)
    if font is None:
        return None
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    left, top, right, bottom = probe.textbbox((0, 0), text, font=font)
    w = (right - left) + pad * 2 * ss
    h = (bottom - top) + pad * 2 * ss
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).text((pad * ss - left, pad * ss - top), text, font=font, fill=255)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    def add_glow(rgb, radius, gain, shift=(0, 0)):
        shifted = mask if shift == (0, 0) else Image.new("L", (w, h), 0)
        if shift != (0, 0):
            shifted.paste(mask, (shift[0] * ss, shift[1] * ss))
        blurred = shifted.filter(ImageFilter.GaussianBlur(radius * ss)).point(lambda v: min(255, int(v * gain * strength)))
        layer = Image.new("RGBA", (w, h), tuple(rgb) + (0,))
        layer.putalpha(blurred)
        out.alpha_composite(layer)

    if glow2 is not None:
        add_glow(glow2, 5, 1.5, (3, 2))
    add_glow(glow, 7, 1.8)
    add_glow(glow, 2, 1.0)
    face = Image.new("RGBA", (w, h), tuple(color) + (0,))
    face.putalpha(mask)
    out.alpha_composite(face)
    return out.resize((w // ss, h // ss), Image.LANCZOS), pad


@lru_cache(maxsize=24)
def _render_score_ring(score, size, color, track, background):
    middle = size / 2
    radius = size * 0.352
    half_stroke = size * 0.036
    angle = math.tau * max(0, min(100, score)) / 100
    end_x, end_y = radius * math.sin(angle), -radius * math.cos(angle)
    pixels = bytearray()
    for y in range(size):
        dy = y + 0.5 - middle
        for x in range(size):
            dx = x + 0.5 - middle
            distance = abs(math.hypot(dx, dy) - radius) - half_stroke
            stroke = track
            if angle > 0 and distance < 0.5:
                position = math.atan2(dx, -dy) % math.tau
                if position <= angle:
                    stroke = color
                else:
                    cap = min(math.hypot(dx, dy + radius), math.hypot(dx - end_x, dy - end_y))
                    stroke = _paint_edge(track, color, cap - half_stroke)
            pixels.extend(_paint_edge(background, stroke, distance))
    return f"P6\n{size} {size}\n255\n".encode("ascii") + pixels


class AnimatedToggle(tk.Canvas):
    _WIDTH, _HEIGHT, _TRACK_WIDTH, _STEPS = 120, 38, 68, 16
    TOGGLE_ON_COLOR = BUTTON_BLUE

    def __init__(self, parent, variable: tk.BooleanVar, off_color: str, border: str, command=None):
        self.scale = max(1.0, parent.winfo_fpixels("1i") / 96)
        self.track_width = self._px(self._TRACK_WIDTH)
        self.track_height = self._px(self._HEIGHT)
        super().__init__(
            parent,
            width=self._px(self._WIDTH),
            height=self.track_height,
            highlightthickness=self._px(1),
            highlightbackground=parent.cget("bg"),
            highlightcolor="#6aa7ff",
            takefocus=True,
            bd=0,
            bg=parent.cget("bg"),
            cursor="hand2",
        )
        self.variable = variable
        self.accent = self.TOGGLE_ON_COLOR
        self.off_color = off_color
        self.border = border
        self.command = command
        self.t = 1.0 if variable.get() else 0.0
        self.target = self.t
        self.hover = False
        self.after_id = None
        self.bind("<Button-1>", self._toggle)
        self.bind("<space>", self._toggle)
        self.bind("<Return>", self._toggle)
        self.bind("<Destroy>", self._cleanup)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self._trace_id = self.variable.trace_add("write", self._on_variable)
        self._draw()

    def _px(self, value):
        return round(value * self.scale)

    def _cleanup(self, _event):
        if self.after_id is not None:
            self.after_cancel(self.after_id)
        self.variable.trace_remove("write", self._trace_id)

    def _set_hover(self, value):
        self.hover = value
        self._draw()

    def _toggle(self, _event=None):
        self.focus_set()
        self.variable.set(not self.variable.get())
        if self.command:
            self.command()
        return "break"

    def _on_variable(self, *_args):
        try:
            self.target = 1.0 if self.variable.get() else 0.0
            if self.after_id is None:
                self._animate()
        except tk.TclError:
            pass

    def _animate(self):
        distance = self.target - self.t
        if self._root().reduced_motion or abs(distance) < 0.04:
            self.t = self.target
            self.after_id = None
            self._draw()
            return
        self.t += distance * 0.30
        self._draw()
        try:
            self.after_id = self.after(12, self._animate)
        except tk.TclError:
            self.after_id = None

    def _frame(self, step, hover):
        background = _tk_rgb(self, self.cget("bg"))
        acc = _tk_rgb(self, self.accent)
        off = _tk_rgb(self, self.off_color)
        border = _tk_rgb(self, self.border)
        key = (background, acc, off, border, step, hover, self.track_width, self.track_height)
        frames = self._root().__dict__.setdefault("_toggle_frames", {})
        photo = frames.get(key)
        if photo is None:
            data = _render_toggle(background, acc, off, border, step / self._STEPS, hover,
                                  self.track_width, self.track_height)
            photo = tk.PhotoImage(data=data, format="PPM", master=self)
            frames[key] = photo
        return photo

    def _draw(self):
        try:
            self.delete("all")
            on = self.variable.get()
            step = round(self.t * self._STEPS)
            image = self._frame(step, self.hover)
            self.create_image(self._px(1), self._px(1), anchor="nw", image=image)
            self.create_text(self._px(74), self._px(20), anchor="w", text="Açık" if on else "Kapalı",
                             fill="#d1e5ff" if self.winfo_rgb(self.cget("bg"))[0] < 32768 else "#203a63",
                             font=("Segoe UI Semibold", 9))
        except tk.TclError:
            pass

class TBoosterApp:
    DARK = {
        "BG": "#1e1e1e", "PANEL": "#252526", "PANEL_2": "#2d2d30", "GLASS": "#252526",
        "GLASS_HI": "#333337", "BORDER": "#3f3f46", "TEXT": "#f1f1f1", "MUTED": "#a7a7a7",
        "ACCENT": "#3794ff", "ACCENT_2": "#569cd6", "GREEN": "#4ec9b0", "RED": "#f44747",
        "GOLD": "#ce9178", "PINK": "#569cd6", "SURFACE": "#181818", "GLOW": "#252526",
        "ICON_INK": "#e8e8e8", "ICON_BG": "#333337",
    }
    LIGHT = {
        "BG": "#fafafa", "PANEL": "#ffffff", "PANEL_2": "#f5f5f5", "GLASS": "#ffffff",
        "GLASS_HI": "#eeeeee", "BORDER": "#e1e1e1", "TEXT": "#1e1e1e", "MUTED": "#6e6e6e",
        "ACCENT": "#005fb8", "ACCENT_2": "#0078d4", "GREEN": "#107c41", "RED": "#d13438",
        "GOLD": "#986801", "PINK": "#0078d4", "SURFACE": "#f3f3f3", "GLOW": "#f3f3f3",
        "ICON_INK": "#ffffff", "ICON_BG": "#5b6472",
    }

    def __init__(self):
        self.preferences = Preferences(self.PAGE_TITLES)
        self.theme_name = self.preferences.theme
        self.palette = dict(self.DARK if self.theme_name == "dark" else self.LIGHT)
        if os.name == "nt":
            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                    f"TBooster.{VERSION}"
                )
            except Exception:
                pass
        self.root = tk.Tk()
        self.root.reduced_motion = self.preferences.reduced_motion
        self.root.withdraw()
        self.root.title(f"{APP_NAME} {VERSION_LABEL}")
        self._apply_window_icon()
        self.root.geometry("1180x780")
        self.root.minsize(1080, 720)
        self.root.configure(bg=self.palette["BG"])
        self.root.protocol("WM_DELETE_WINDOW", self.animate_close)
        try:
            self.root.attributes("-alpha", 0.02)
        except Exception:
            pass

        self.events = queue.Queue()
        self.busy = False
        self.boost_mode = "smart"
        self.metrics_busy = False
        self.closing = False
        self.open_step = 0
        self.current_page = "dashboard"
        self.logo_img = None
        self.nvidia_icon_img = None
        self.amd_icon_img = None
        self.intel_icon_img = None
        self.driver_brand_cache = {}
        self.asset_cache = {}
        self.gpu_brand_label = None
        self.board_brand_label = None
        self.nav_icon_cache = {}
        self.sidebar_renderers = []
        self.scroll_canvases = {}
        self.log_history: list[str] = []
        self.log_query = tk.StringVar(master=self.root)
        self.log_query.trace_add("write", self._render_logs)
        self.info = {"Build": "T-Booster Yükleniyor…", "CPU": "Yükleniyor…", "GPU": "Yükleniyor…", "RAM": "—", "Modules": "—"}
        self.xmp_busy = False
        self.xmp_data = {}
        self.xmp_vars = {
            "status": tk.StringVar(value="RAM profili analiz ediliyor…"),
            "board": tk.StringVar(value="Anakart: Yükleniyor…"),
            "bios": tk.StringVar(value="BIOS: Yükleniyor…"),
            "summary": tk.StringVar(value="Bellek özeti hazırlanıyor…"),
            "profile": tk.StringVar(value="D.O.C.P./XMP durumu BIOS üzerinden doğrulanır."),
            "modules": tk.StringVar(value="RAM modülleri okunuyor…"),
        }
        self.driver_busy = False
        self.driver_data = {}
        self.driver_vars = {
            "status": tk.StringVar(value="Ekran kartı ve anakart algılanıyor…"),
            "gpu": tk.StringVar(value="Ekran kartı: Yükleniyor…"),
            "gpu_route": tk.StringVar(value="Resmî sürücü yönlendirmesi hazırlanıyor…"),
            "board": tk.StringVar(value="Anakart: Yükleniyor…"),
            "board_route": tk.StringVar(value="Üretici destek sayfası hazırlanıyor…"),
        }
        self.game_exe_var = tk.StringVar(value="Henüz oyun EXE seçilmedi")
        self.game_priority_var = tk.StringVar(value="Normal Üstü")
        self.game_status_var = tk.StringVar(value="Oyun oturumu hazır")
        self.game_session_active = False
        self.network_interrupt_var = tk.BooleanVar(value=False)
        self.network_status_var = tk.StringVar(value="Ethernet profili uygulanmadı")
        self.nvidia_game_status_var = tk.StringVar(value="Oyun bazlı NVIDIA profili hazır")
        self.bios_status_var = tk.StringVar(value="BIOS / Re-Size BAR analizi henüz çalıştırılmadı")
        self.microsoft_apps_status_var = tk.StringVar(value="Microsoft uygulama temizliği çalıştırılmadı")
        detected_presentmon = v50tools.find_presentmon(APP_DIR)
        self.presentmon_path_var = tk.StringVar(
            value=str(detected_presentmon) if detected_presentmon else "PresentMon.exe seçilmedi"
        )
        self.benchmark_duration_var = tk.StringVar(value="30")
        self.benchmark_status_var = tk.StringVar(value="Önce/Sonra FPS testi hazır")
        self.benchmark_result_var = tk.StringVar(value="Henüz ölçüm yapılmadı")
        self.startup_status_var = tk.StringVar(value="Başlangıç uygulamaları henüz taranmadı")
        self.backup_center_status_var = tk.StringVar(value="Yedek merkezi hazır")
        self.app_recovery_status_var = tk.StringVar(value="Silinen uygulama kaydı kontrol edilmedi")
        self.backup_text_widget = None
        self.storage_detail_text = None
        self.disk_info_body = None
        self.disk_info_last = []
        self.disk_info_status_var = tk.StringVar(value="T-Booster Disk Info gerçek SMART verisini hazırlıyor…")
        self.smart_scan_busy = False
        self.monitor_results: list[dict] = []
        self.detected_games: list[dict] = []
        self.system_check_results: list[dict] = []
        self.smart_scan_status_var = tk.StringVar(value="Monitör, oyunlar ve sistem kontrolleri hazırlanıyor…")
        self.monitor_cards_body = None
        self.game_cards_body = None
        self.system_check_body = None
        self.recovery_tree = None
        self.recovery_items = {}
        self.hardware_vars = {
            "windows": tk.StringVar(value="Yükleniyor…"),
            "cpu": tk.StringVar(value="Yükleniyor…"),
            "board": tk.StringVar(value="Yükleniyor…"),
            "bios": tk.StringVar(value="Yükleniyor…"),
            "gpu": tk.StringVar(value="Yükleniyor…"),
            "ram": tk.StringVar(value="Yükleniyor…"),
            "storage": tk.StringVar(value="Yükleniyor…"),
        }
        self.status_var = tk.StringVar(value="Pencere hazır — donanım bilgileri arka planda yükleniyor.")
        self.goodbyedpi = TemporaryGoodbyeDpi(self.root, self.status_var, APP_DIR / "goodbyedpi")
        self.verify_var = tk.StringVar(value="Geri alma ve doğrulama hazır")
        self.page_title_var = tk.StringVar(value="Kontrol Merkezi")
        self.metric_vars = {
            "cpu": tk.StringVar(value="CPU hazırlanıyor…"), "gpu": tk.StringVar(value="GPU hazırlanıyor…"),
            "ram": tk.StringVar(value="RAM hazırlanıyor…"), "disk": tk.StringVar(value="Disk hazırlanıyor…"),
        }
        self.metric_progress = {}
        self.metric_values = {"cpu": 0.0, "gpu": 0.0, "ram": 0.0, "disk": 0.0}
        self.metric_targets = dict(self.metric_values)
        self.option_vars = {}
        self._create_option_vars()
        self.release_ui = ReleaseUi(self, AnimatedToggle)
        self._build_styles()
        self._apply_native_window_effects()
        startup_logo = APP_DIR / "TB_logo_55.png"
        self.startup = StartupScene(self.root, APP_NAME, VERSION_LABEL, AUTHOR,
                                    startup_logo if startup_logo.exists() else LOGO_FILE,
                                    self._prepare_ui, self._finish_startup, show_startup_error,
                                    reduced_motion=self.root.reduced_motion)

    def _prepare_ui(self):
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        width = min(1280, screen_width - 60)
        height = min(860, screen_height - 80)
        x = max((screen_width - width) // 2, 10)
        y = max((screen_height - height) // 2, 10)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self._build_ui()
        self._bind_global_mousewheel()
        self.root.bind("<Control-k>", self.release_ui.search)

    def _finish_startup(self):
        self.root.deiconify()
        self.root.lift()
        self.root.after(1, self.animate_open)
        self.root.after(80, self._poll_events)
        self.root.after(320, self._schedule_metrics_probe)
        self.root.after(700, self._start_hardware_probe)
        self.root.after(1600, self._start_xmp_probe)
        self.root.after(2300, self._start_driver_probe)
        self.root.after(3800, self.start_smart_scan)
        self.root.after(40, self._animate_metric_bars)

    def action_button(self, parent, text, command, **options):
        return tk.Button(parent, text=text, command=command, bg=BUTTON_BLUE, fg=BUTTON_TEXT,
                         activebackground=BUTTON_HOVER, activeforeground=BUTTON_TEXT,
                         disabledforeground="#adc5e8", highlightbackground=parent.cget("bg"),
                         highlightcolor="#79b0ff", highlightthickness=1, relief="flat",
                         bd=0, font=("Segoe UI Semibold", 9), padx=12, pady=7,
                         cursor="hand2", **options)

    def _create_option_vars(self):
        defaults = {
            "game_mode": True, "game_dvr_off": True, "hags": True, "mouse_accel_off": True,
            "focus_assist_off": True, "power_throttle_off": True, "hpet_cleanup": True,
            "msi_mode": True, "xbox_cleanup": True, "mpo_off": False, "fullscreen_opt_off": False,
            "dark_theme": False, "long_paths": True, "file_extensions": True, "hidden_files": True,
            "lock_screen_off": False, "bing_search_off": True, "recommendations_off": True,
            "taskbar_search_icon": True, "taskview_off": True,
            "numlock_on": False, "sticky_keys_off": False, "taskbar_badges_off": True,
            "aero_shake_off": False, "app_tracking_off": True, "sync_ads_off": True,
            "transparency_off": True, "widgets_off": True, "copilot_off": True, "end_task_menu": False,
            "logon_blur_off": True, "windows_spotlight_off": False,
            "lock_notifications_off": True, "lock_camera_off": True,
            "tray_icons_always": False, "explorer_separate_process": True,
            "full_path_title": False, "autoplay_off": True,
            "advertising_id_off": True, "shared_experiences_off": True,
            "edge_background_off": True, "device_metadata_off": False,
            "welcome_experience_off": True, "fast_startup_off": False,
            "driver_updates_off": False, "store_auto_updates_off": False,
            "ultra_mmcss_safe": False,
            "ultra_cs2_session_priority": False,
            "trim_enable": False,
            "nvme_ac_performance": False,
            "ntfs_memoryusage_2": False,
            "ultra_v53_cpu_latency": False,
            "ultra_v53_storage_latency": False,
            "ultra_v53_device_performance": False,
            "ultra_v53_game_gpu": False,
            "ultra_v53_ethernet_safe": False,
        }
        for tweak in TB_200_TWEAKS:
            defaults.setdefault(tweak["key"], False)
        for key, value in defaults.items():
            self.option_vars[key] = tk.BooleanVar(value=value)

    @staticmethod
    def _mix(c1, c2, amount):
        a = tuple(int(c1[i:i+2], 16) for i in (1, 3, 5)); b = tuple(int(c2[i:i+2], 16) for i in (1, 3, 5))
        rgb = tuple(round(a[i] + (b[i] - a[i]) * amount) for i in range(3))
        return "#{:02x}{:02x}{:02x}".format(*rgb)

    def _apply_native_window_effects(self):
        try:
            self.root.update_idletasks(); hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()); dwmapi = ctypes.windll.dwmapi
            def set_attr(attr, value):
                c_value = ctypes.c_int(value)
                dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(c_value), ctypes.sizeof(c_value))
            set_attr(20, 1); set_attr(33, 2)
            set_attr(38, 1)  # DWMSBT_NONE
        except Exception as exc:
            core.log_line(f"Pencere görünümü ayarlanamadı: {exc}")

    def _build_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Neon.Treeview",
            background=self.palette["PANEL_2"], fieldbackground=self.palette["PANEL_2"], foreground=self.palette["TEXT"],
            bordercolor=self.palette["BORDER"], lightcolor=self.palette["PANEL_2"], darkcolor=self.palette["PANEL_2"],
            rowheight=26, relief="flat", font=("Segoe UI", 9),
        )
        style.configure(
            "Neon.Treeview.Heading",
            background=self.palette["SURFACE"], foreground=self.palette["ACCENT"], relief="flat",
            font=("Segoe UI Semibold", 9, "bold"), bordercolor=self.palette["BORDER"],
        )
        style.map("Neon.Treeview", background=[("selected", self._mix(self.palette["ACCENT_2"], self.palette["PANEL_2"], 0.55))],
                  foreground=[("selected", "#ffffff")])
        style.map("Neon.Treeview.Heading", background=[("active", self.palette["GLASS_HI"])])
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", self.palette["PANEL_2"])],
            background=[("readonly", self.palette["PANEL_2"])],
            foreground=[("readonly", self.palette["TEXT"])],
            selectbackground=[("readonly", self.palette["PANEL_2"])],
            selectforeground=[("readonly", self.palette["TEXT"])],
        )
        try:
            self.root.option_add("*TCombobox*Listbox.background", self.palette["PANEL_2"])
            self.root.option_add("*TCombobox*Listbox.foreground", self.palette["TEXT"])
            self.root.option_add("*TCombobox*Listbox.selectBackground", self.palette["ACCENT_2"])
            self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        except Exception:
            pass
        configure_scrollbars(self.root, style, self.theme_name, self.palette)
        style.configure(
            "TCombobox",
            fieldbackground=self.palette["PANEL_2"],
            background=self.palette["PANEL_2"],
            foreground=self.palette["TEXT"],
            arrowcolor=self.palette["ACCENT"],
            bordercolor=self.palette["BORDER"],
            padding=5,
        )

    def _load_scaled_asset(self, path, size, cache_key):
        cached = self.asset_cache.get(cache_key)
        if cached is not None:
            return cached
        if not Path(path).exists():
            return None
        try:
            if Image is not None and ImageTk is not None:
                img = Image.open(path).convert("RGBA")
                ratio = min(size / max(1, img.width), size / max(1, img.height))
                new_size = (max(1, int(img.width * ratio)), max(1, int(img.height * ratio)))
                img = img.resize(new_size, Image.LANCZOS)
                photo = ImageTk.PhotoImage(img)
            else:
                original = tk.PhotoImage(file=str(path))
                x_factor = max(1, round(original.width() / size))
                y_factor = max(1, round(original.height() / size))
                photo = original.subsample(x_factor, y_factor)
            self.asset_cache[cache_key] = photo
            return photo
        except Exception as exc:
            core.log_line(f"Görsel ölçekleme hatası ({Path(path).name}): {exc}")
            return None

    def _apply_window_icon(self):
        """Set the window/taskbar icon, with a real fallback instead of a
        silent 'except: pass' that could leave the window with no icon at
        all and no way to tell why. iconbitmap(.ico) is tried first since
        that is the officially correct, most reliable way to set an icon on
        Windows — it understands every size baked into the .ico and is what
        the taskbar, alt-tab and titlebar all read. iconphoto(.png) is used
        only if that isn't available. The icon is re-applied once more a
        moment after the window is shown, because on some Windows/Tk builds
        an icon set before the window is first mapped doesn't stick."""
        applied = False
        if APP_ICON_FILE.exists():
            try:
                self.root.iconbitmap(default=str(APP_ICON_FILE))
                applied = True
            except Exception as exc:
                core.log_line(f"Uygulama ikonu (TB.ico) yüklenemedi: {exc}")
        else:
            core.log_line(f"Uygulama ikonu bulunamadı: {APP_ICON_FILE}")
        if not applied and LOGO_FILE.exists():
            try:
                self._root_icon_photo = tk.PhotoImage(file=str(LOGO_FILE))
                self.root.iconphoto(True, self._root_icon_photo)
                applied = True
            except Exception as exc:
                core.log_line(f"Uygulama ikonu (TB_logo.png) yüklenemedi: {exc}")
        if applied:
            self.root.after(150, self._reapply_window_icon)

    def _reapply_window_icon(self):
        try:
            if APP_ICON_FILE.exists():
                self.root.iconbitmap(default=str(APP_ICON_FILE))
        except Exception:
            pass

    def _load_logo(self):
        small_logo = APP_DIR / "TB_logo_74.png"
        return self._load_scaled_asset(small_logo if small_logo.exists() else LOGO_FILE, 74, ("header-logo",))

    def _rebuild_ui(self):
        progress = self.main_progress.value
        previous_pages = tuple(self.pages)
        sfc_bar = getattr(self, "tb_sfc_progress", None)
        sfc_progress = sfc_bar.value if sfc_bar is not None else 0
        for widget in self.root.winfo_children(): widget.destroy()
        self.metric_progress = {}
        self.scroll_canvases = {}
        self.nav_icon_cache = {}
        self.sidebar_renderers = []
        self._build_styles()
        self.root.configure(bg=self.palette["BG"])
        self._build_ui()
        for name in previous_pages:
            self._get_page(name)
        self.main_progress.value = progress
        if "toolbox" in self.pages and self.tb_sfc_progress is not None:
            self.tb_sfc_progress.value = sfc_progress
        self._reapply_window_icon()

    def save_preferences(self):
        try:
            self.preferences.save()
        except OSError as error:
            self.status_var.set(f"Arayüz tercihleri kaydedilemedi. {error}")

    def switch_theme(self, theme_name):
        self.theme_name = theme_name
        self.preferences.theme = theme_name
        self.palette = dict(self.DARK if theme_name == "dark" else self.LIGHT)
        self.save_preferences()
        self._rebuild_ui()

    _OPEN_STEPS = 24

    def animate_open(self):
        if self.closing:
            return
        if self.open_step == 0:
            self._fade_started = time.monotonic()
        ratio = 1.0 if self.root.reduced_motion else min(1.0, (time.monotonic() - self._fade_started) / 0.18)
        self.open_step = self._OPEN_STEPS if ratio == 1.0 else max(1, int(ratio * self._OPEN_STEPS))
        eased = 1 - (1 - ratio) ** 3  # ease-out cubic: quick start, gentle settle
        try:
            self.root.attributes("-alpha", eased)
        except Exception:
            pass
        if ratio < 1.0:
            self.root.after(16, self.animate_open)
        else:
            self.root.lift(); self.root.focus_force()

    def animate_close(self):
        if self.closing: return
        self.goodbyedpi.stop()
        try:
            v49tools.stop_active_session()
        except Exception as exc:
            core.log_line(f"Oyun oturumu kapanış temizliği: {exc}")
        try:
            v50tools.stop_presentmon_capture()
        except Exception as exc:
            core.log_line(f"PresentMon kapanış temizliği: {exc}")
        self.closing = True
        if self.root.reduced_motion:
            self.root.destroy()
            return
        self.close_step = 12
        start_opacity = self.root.attributes("-alpha")
        def step():
            self.close_step -= 1; ratio = max(0.0, self.close_step / 12.0)
            try: self.root.attributes("-alpha", start_opacity * ratio)
            except Exception: pass
            if self.close_step > 0: self.root.after(12, step)
            else: self.root.destroy()
        step()

    def _build_ui(self):
        header = tk.Canvas(self.root, height=112, bg=self.palette["BG"], highlightthickness=0, bd=0)
        header.pack(fill="x")
        header.bind("<Configure>", lambda _e: self._draw_header(header), add="+")
        header.tag_bind("app_logo", "<Enter>", lambda _e: header.configure(cursor="hand2"))
        header.tag_bind("app_logo", "<Leave>", lambda _e: header.configure(cursor=""))
        header.tag_bind("app_logo", "<ButtonRelease-1>", self.release_ui.show_asya_message)

        main = tk.Frame(self.root, bg=self.palette["BG"])
        main.pack(fill="both", expand=True, padx=14, pady=(8, 14))
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)

        sidebar_scale = min(1.55, max(1.0, self.root.winfo_fpixels("1i") / 96))
        self.sidebar_shell = tk.Frame(
            main,
            bg=self.palette["PANEL"],
            highlightbackground=self.palette["BORDER"],
            highlightthickness=1,
            width=round(250 * sidebar_scale),
        )
        self.sidebar_shell.grid(row=0, column=0, sticky="nsw", padx=(0, 10))
        self.sidebar_shell.grid_propagate(False)
        self.sidebar_canvas = tk.Canvas(
            self.sidebar_shell,
            bg=self.palette["PANEL"],
            highlightthickness=0,
            bd=0,
            yscrollincrement=28,
        )
        self.sidebar_scroll = ttk.Scrollbar(self.sidebar_shell, orient="vertical", command=self.sidebar_canvas.yview)
        self.sidebar_canvas.configure(yscrollcommand=self.sidebar_scroll.set)
        self.sidebar_scroll.pack(side="right", fill="y")
        self.sidebar_canvas.pack(side="left", fill="both", expand=True)
        self.sidebar = tk.Frame(self.sidebar_canvas, bg=self.palette["PANEL"])
        self.sidebar_window_id = self.sidebar_canvas.create_window((0, 0), window=self.sidebar, anchor="nw")
        self.sidebar.bind("<Configure>", lambda _e: self._refresh_sidebar_layout())
        self.sidebar_canvas.bind("<Configure>", lambda e: self._resize_sidebar_inner(e))

        self.content = tk.Frame(main, bg=self.palette["BG"])
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_rowconfigure(1, weight=1)
        self.content.grid_columnconfigure(0, weight=1)
        self._build_sidebar()
        self._build_content()
        self._refresh_sidebar_layout()

    def _refresh_sidebar_layout(self):
        try:
            self.sidebar_canvas.configure(scrollregion=self.sidebar_canvas.bbox("all"))
        except Exception:
            pass

    def _resize_sidebar_inner(self, event):
        try:
            self.sidebar_canvas.itemconfigure(self.sidebar_window_id, width=max(220, event.width - 2))
            self._refresh_sidebar_layout()
        except Exception:
            pass

    def _header_backdrop(self, canvas, width, height):
        if not _aa_ready():
            return None
        try:
            bucket = ((width + 63) // 64) * 64
            cache = self.__dict__.setdefault("_aa_header_cache", {})
            key = (self.theme_name, bucket, height)
            photo = cache.get(key)
            if photo is None:
                bg = _tk_rgb(canvas, self.palette["BG"])
                panel = _tk_rgb(canvas, self.palette["PANEL_2"])
                if len(cache) > 8:
                    cache.clear()
                photo = ImageTk.PhotoImage(_render_header_backdrop(bucket, height, bg, panel, [], 0.0, line=None))
                cache[key] = photo
            return photo
        except Exception:
            return None

    def _neon_title(self, canvas):
        if not _aa_ready() or ImageFont is None:
            return None
        cache = self.__dict__.setdefault("_aa_title_cache", {})
        key = ("title", self.theme_name)
        if key in cache:
            return cache[key]
        try:
            face = _tk_rgb(canvas, self.palette["TEXT"])
            glow = face
            rendered = _render_neon_text("T-BOOSTER", 38, face, glow, None, 0.0)
            if rendered is None:
                return None
            image, pad = rendered
            cache[key] = (ImageTk.PhotoImage(image), pad)
            return cache[key]
        except Exception:
            return None

    def _draw_header(self, canvas):
        canvas.delete("all")
        width = max(1100, canvas.winfo_width() or 1100)
        height = 112
        backdrop = self._header_backdrop(canvas, width, height)
        if backdrop is not None:
            canvas.create_image(0, 0, anchor="nw", image=backdrop)
        else:
            for y in range(height):
                amount = min(1.0, y / max(1, height - 1))
                canvas.create_line(0, y, width, y, fill=self._mix(self.palette["BG"], self.palette["PANEL"], amount * 0.82))

            for x, y, radius, color in (
                (45, 18, 92, self.palette["ACCENT"]),
                (290, -5, 70, self.palette["ACCENT_2"]),
                (width - 70, 12, 110, self.palette["ACCENT"]),
            ):
                for index in range(3):
                    rr = radius + index * 18
                    fill = self._mix(color, self.palette["BG"], 0.70 + index * 0.08)
                    canvas.create_oval(x - rr, y - rr, x + rr, y + rr, fill=fill, outline="")

        canvas.create_line(0, height - 1, width, height - 1, fill=self.palette["BORDER"], width=1)
        logo = self._load_logo()
        if logo is not None:
            canvas.create_image(58, 56, image=logo, tags="app_logo")
        else:
            canvas.create_oval(22, 20, 94, 92, fill=self.palette["ACCENT_2"], outline="", tags="app_logo")
            canvas.create_text(58, 56, text="T", fill="white", font=("Segoe UI Black", 26, "bold"), tags="app_logo")

        neon_title = self._neon_title(canvas)
        if neon_title is not None:
            canvas.create_image(106 - neon_title[1], 31, anchor="w", image=neon_title[0])
        else:
            canvas.create_text(108, 33, anchor="w", text="T-BOOSTER", fill=self.palette["PINK"], font=("Segoe UI Black", 24, "bold"))
            canvas.create_text(106, 31, anchor="w", text="T-BOOSTER", fill=self.palette["TEXT"], font=("Segoe UI Black", 24, "bold"))
        canvas.create_text(108, 59, anchor="w", text="PERFORMANCE CONTROL CENTER", fill=self.palette["ACCENT"], font=("Segoe UI Semibold", 9, "bold"))
        canvas.create_text(108, 82, anchor="w", text="Gerçek FPS ölçümü  •  Güvenli geri alma  •  200 tweak  •  26 araç  •  Donanım analizi", fill=self.palette["MUTED"], font=("Segoe UI", 9))

        badge_x2 = width - 24
        badge_x1 = badge_x2 - 138
        self._round_rect(canvas, badge_x1, 25, badge_x2, 61, 16, fill=self.palette["PANEL_2"], outline=self.palette["ACCENT"], width=1)
        canvas.create_text((badge_x1 + badge_x2) / 2, 43, text=VERSION_LABEL, fill=self.palette["TEXT"], font=("Segoe UI Semibold", 10, "bold"))
        canvas.create_text(badge_x2, 79, anchor="e", text=f"Yapımcı: {AUTHOR}", fill=self.palette["MUTED"], font=("Segoe UI", 8))

    def _bind_recursive(self, widget, command, exclude=()):
        if widget in exclude: return
        widget.bind("<Button-1>", lambda _event: command(), add="+")
        for child in widget.winfo_children(): self._bind_recursive(child, command, exclude)

    def _load_fixed_gpu_icon(self, path, cache_name):
        size = min((32, 40, 48), key=lambda option: abs(option - 32 * self.root.winfo_fpixels("1i") / 96))
        small_icon = path.with_name(f"{path.stem}_{size}.png")
        image = self._load_scaled_asset(small_icon if small_icon.exists() else path, size, (cache_name, size))
        setattr(self, cache_name, image)
        return image

    def _load_nvidia_icon(self):
        return self._load_fixed_gpu_icon(NVIDIA_ICON_FILE, "nvidia_icon_img")

    def _load_amd_icon(self):
        return self._load_fixed_gpu_icon(AMD_ICON_FILE, "amd_icon_img")

    def _load_intel_icon(self):
        return self._load_fixed_gpu_icon(INTEL_ICON_FILE, "intel_icon_img")

    def _load_driver_brand_icon(self, brand_name):
        brand_name = str(brand_name or "unknown").casefold()
        if brand_name in self.driver_brand_cache:
            return self.driver_brand_cache[brand_name]

        path = DRIVER_ICONS_DIR / f"{brand_name}.png"
        if not path.exists():
            path = DRIVER_ICONS_DIR / "unknown.png"
        if not path.exists():
            return None
        small_icon = path.with_name(f"{path.stem}_58.png")
        image = self._load_scaled_asset(small_icon if small_icon.exists() else path, 58,
                                        ('driver-brand', brand_name, self.theme_name))
        if image is not None:
            self.driver_brand_cache[brand_name] = image
        return image

    def _set_driver_brand_label(self, label, brand_name):
        if label is None or not label.winfo_exists():
            return
        image = self._load_driver_brand_icon(brand_name)
        if image is None:
            label.configure(image="", text=str(brand_name).upper())
            label.image = None
            return
        label.configure(image=image, text="")
        label.image = image

    def _load_ui_icon(self, name, size, ink):
        key = (name, size, ink)
        if key not in self.nav_icon_cache:
            data = render_line_icon(name, size, _tk_rgb(self.root, ink))
            self.nav_icon_cache[key] = tk.PhotoImage(master=self.root, data=data, format="PNG")
        return self.nav_icon_cache[key]

    def _load_game_card_icon(self, game_id, size=26):
        path = GAME_ICON_FILES.get(str(game_id or "").casefold())
        if not path or not Path(path).exists():
            return None
        return self._load_scaled_asset(path, size, ("game-card-icon", str(game_id).casefold(), size))

    def _round_rect(self, canvas, x1, y1, x2, y2, radius, *, fill, outline, width=1):
        x, y = round(x1), round(y1)
        w, h = round(x2) - x, round(y2) - y
        if w <= 0 or h <= 0:
            return
        key = (w, h, radius, _tk_rgb(canvas, fill), _tk_rgb(canvas, outline), width if outline else 0)
        photos = canvas.__dict__.setdefault("_rounded_photos", {})
        photo = photos.get(key)
        if photo is None:
            if len(photos) >= 32:
                del photos[next(iter(photos))]
            photo = tk.PhotoImage(master=canvas, data=_render_round_rect(*key), format="PNG")
            photos[key] = photo
        canvas.create_image(x, y, anchor="nw", image=photo)

    def _draw_sidebar_card(self, canvas, icon, text, description, hover=False, active=False):
        canvas.delete("all")
        width = max(220, canvas.winfo_width())
        height = int(canvas.cget("height"))
        middle = height / 2
        accent = "#a6d5fa"
        border = accent if active else BUTTON_HOVER
        fill = BUTTON_HOVER if hover or active else BUTTON_BLUE
        self._round_rect(canvas, 2, 3, width - 3, height - 3, 15, fill=fill, outline=border)
        if active:
            self._round_rect(canvas, 5, 14, 8, height - 14, 1.5, fill=accent, outline="")

        scale = max(1.0, canvas.winfo_fpixels("1i") / 96)
        size = min(36, round(25 * scale))
        pad = size / 2 + 6
        center = 16 + pad
        self._round_rect(canvas, center - pad, middle - pad, center + pad, middle + pad, 11,
                         fill=BUTTON_ACTIVE, outline=self._mix(accent, BUTTON_ACTIVE, 0.68))
        canvas.create_image(center, middle, image=self._load_ui_icon(icon, size, "#e1f1ff"), tags="nav_icon")
        x = center + pad + 10
        canvas.create_text(x, middle - 7 * scale, anchor="w", text=text, fill=BUTTON_TEXT,
                           font=("Segoe UI Semibold", 10, "bold"))
        canvas.create_text(x, middle + 11 * scale, anchor="w", text=description, fill="#d7e7ff", font=("Segoe UI", 8))
        canvas.create_text(width - 15, middle, text="›", fill=accent, font=("Segoe UI Semibold", 14, "bold"))

    def _sidebar_card(self, parent, icon, text, description, command, page_key=None):
        frame = tk.Frame(parent, bg=self.palette["PANEL"], cursor="hand2")
        frame.pack(fill="x", padx=10, pady=3)
        height = max(62, round(57 * frame.winfo_fpixels("1i") / 96))
        canvas = tk.Canvas(frame, height=height, bg=self.palette["PANEL"], highlightthickness=0, bd=0, cursor="hand2")
        canvas.pack(fill="x", expand=True)
        state = {"hover": False}
        last_draw = None

        def render(_event=None):
            nonlocal last_draw
            width = canvas.winfo_width()
            active = self.current_page == page_key
            drawing = (width, canvas.winfo_height(), state["hover"], active)
            if width > 1 and drawing != last_draw:
                self._draw_sidebar_card(canvas, icon, text, description, hover=state["hover"], active=active)
                last_draw = drawing

        def on_enter(_event=None):
            state["hover"] = True
            render()

        def on_leave(_event=None):
            state["hover"] = False
            render()

        for widget in (frame, canvas):
            widget.bind("<Enter>", on_enter, add="+")
            widget.bind("<Leave>", on_leave, add="+")
            widget.bind("<Button-1>", lambda _e: command(), add="+")
        canvas.bind("<Configure>", render, add="+")
        if page_key:
            self.sidebar_renderers.append(render)
        self._refresh_sidebar_layout()
        return frame

    def _roblox_player_running(self):
        process_names = {"robloxplayerbeta.exe", "robloxplayerlauncher.exe", "windows10universal.exe"}
        if psutil:
            try:
                for process in psutil.process_iter(["name"]):
                    if str(process.info.get("name") or "").casefold() in process_names:
                        return True
            except Exception:
                pass
        output = run_text_command(["tasklist.exe", "/FO", "CSV", "/NH"], timeout=6).casefold()
        return any(name in output for name in process_names)

    def unlock_roblox_fps(self):
        try:
            if self._roblox_player_running():
                close_now = messagebox.askyesno(
                    "Roblox açık",
                    "Roblox şu anda açık. Oyun açıkken dosya tekrar eski değere dönebilir.\n\n"
                    "Roblox'u şimdi kapatıp FPS kilidini kaldırayım mı?",
                    parent=self.root,
                )
                if not close_now:
                    self.status_var.set("Roblox FPS işlemi iptal edildi — önce oyunu kapat.")
                    return
                for image_name in ("RobloxPlayerBeta.exe", "RobloxPlayerLauncher.exe", "Windows10Universal.exe"):
                    try:
                        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                        subprocess.run(
                            ["taskkill.exe", "/F", "/IM", image_name],
                            capture_output=True,
                            timeout=6,
                            creationflags=flags,
                            errors="ignore",
                        )
                    except Exception:
                        pass
                time.sleep(0.8)

            result = set_roblox_framerate_cap(9999)
            old_value = result.get("old_cap")
            self.status_var.set("Roblox FPS sınırı 9999 olarak ayarlandı.")
            self._append_log(
                f"ROBLOX FPS: FramerateCap {old_value} -> 9999 | Yedek: {result.get('backup')}"
            )
            messagebox.showinfo(
                "Roblox FPS Kilidi Kaldırıldı",
                "Roblox FPS sınırı başarıyla 9999 yapıldı.\n\n"
                f"Eski değer: {old_value}\n"
                f"Dosya: {result.get('path')}\n\n"
                "Roblox'u yeniden açabilirsin. Ekran kartı sürücüsünde ayrıca FPS sınırı varsa onu da kapatman gerekir.",
                parent=self.root,
            )
        except FileNotFoundError as exc:
            self.status_var.set("Roblox ayar dosyası bulunamadı.")
            self._append_log(f"ROBLOX FPS DOSYA HATASI: {exc}")
            messagebox.showwarning("Roblox Ayarı Bulunamadı", str(exc), parent=self.root)
        except Exception as exc:
            self.status_var.set("Roblox FPS sınırı değiştirilemedi.")
            self._append_log(f"ROBLOX FPS HATASI: {exc}")
            messagebox.showerror(
                "Roblox FPS Hatası",
                f"FPS sınırı değiştirilemedi:\n{exc}",
                parent=self.root,
            )

    def _bind_global_mousewheel(self):
        self.root.bind_all("<MouseWheel>", self._on_global_mousewheel, add="+")
        self.root.bind_all("<Button-4>", self._on_global_mousewheel, add="+")
        self.root.bind_all("<Button-5>", self._on_global_mousewheel, add="+")

    def _is_descendant(self, widget, ancestor):
        current = widget
        while current is not None:
            if current == ancestor:
                return True
            try:
                parent_name = current.winfo_parent()
            except Exception:
                return False
            if not parent_name:
                return False
            try:
                current = current._nametowidget(parent_name)
            except Exception:
                return False
        return False

    def _mousewheel_units(self, event):
        if getattr(event, "num", None) == 4:
            return -3
        if getattr(event, "num", None) == 5:
            return 3
        delta = int(getattr(event, "delta", 0))
        if delta == 0:
            return 0
        steps = max(1, abs(delta) // 120)
        return -steps if delta > 0 else steps

    def _on_global_mousewheel(self, event):
        try:
            units = self._mousewheel_units(event)
            if units == 0:
                return
            hovered = self.root.winfo_containing(event.x_root, event.y_root)
            target = None
            if hovered is not None and hasattr(self, "sidebar_canvas") and self._is_descendant(hovered, self.sidebar_shell):
                target = self.sidebar_canvas
            else:
                target = self.scroll_canvases.get(self.current_page)
            if target is None or not target.winfo_exists():
                return
            target.yview_scroll(units, "units")
            return "break"
        except Exception:
            return

    def _build_sidebar(self):
        top = tk.Frame(self.sidebar, bg=self.palette["PANEL"])
        top.pack(fill="x", pady=(14, 7))
        tk.Label(top, text="T-BOOSTER CONTROL", bg=self.palette["PANEL"], fg=self.palette["ACCENT"], font=("Segoe UI Semibold", 8, "bold")).pack(anchor="w", padx=14)
        tk.Label(top, textvariable=self.page_title_var, bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI Semibold", 16, "bold")).pack(anchor="w", padx=14, pady=(3, 0))
        tk.Label(top, text="Güvenli performans merkezi", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8)).pack(anchor="w", padx=14, pady=(2, 0))

        self._theme_switch(self.sidebar)
        self._sidebar_search(self.sidebar)
        self.release_ui.build_favorites(self.sidebar, BUTTON_BLUE, BUTTON_HOVER)
        pages = (
            ("about", "about", "Uygulama ve Krediler", "Profiller, pencere ve yapımcı"),
            ("dashboard", "home", "Kontrol Merkezi", "Canlı sistem özeti"),
            ("vpn", "vpn", "VPN", "Geçici erişim oturumu"),
            ("toolbox", "tools", "Araç Kutusu", "26 bakım ve sistem aracı"),
            ("gaming", "game", "Oyun Modu", "Oyun ayarlarını yönet"),
            (None, "roblox", "Roblox FPS Kilidi", "FPS sınırlamasını kaldır"),
            ("windows", "windows", "Windows Ayarları", "Windows ince ayarları"),
            ("tools", "performance", "Performans Araçları", "FPS ve sistem araçları"),
            ("smartscan", "scan", "Sistemi Tara", "Monitör, oyun ve sistem taraması"),
            ("diskinfo", "disk", "T-Booster Disk Info", "SMART ve disk sağlığı"),
            ("v50", "benchmark", "T-Booster FPS LAB", "FPS ölçümü ve karşılaştırma"),
            ("tweak100", "tweaks", "200 Tweak Paketi", "Gelişmiş ayar seçenekleri"),
            ("xmp", "memory", "D.O.C.P. / XMP", "Bellek profili ve modüller"),
            ("restore", "restore", "Tüm Ayarları Geri Al", "Sistem ayarlarını geri yükle"),
            ("logs", "logs", "İşlem Günlüğü", "Etkinlikleri izle ve dışa aktar"),
        )
        for page, icon, title, description in pages:
            command = self.unlock_roblox_fps if page is None else lambda key=page: self.show_page(key)
            self._sidebar_card(self.sidebar, icon, title, description, command, page_key=page)

        spacer = tk.Frame(self.sidebar, bg=self.palette["PANEL"])
        spacer.pack(fill="both", expand=True)
        bottom = tk.Frame(self.sidebar, bg=self.palette["PANEL"])
        bottom.pack(fill="x", padx=10, pady=10)
        tk.Label(bottom, text=f"{APP_NAME} {VERSION_LABEL}", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI Semibold", 8)).pack(anchor="w", padx=4)
        tk.Label(bottom, text=f"Yapımcı: {AUTHOR}", bg=self.palette["PANEL"], fg=self.palette["ACCENT"], font=("Segoe UI", 8)).pack(anchor="w", padx=4, pady=(0, 6))
        self._mini_action(bottom, "↶ TÜM AYARLARI GERİ AL", self.start_restore, self.palette["RED"])
        self._mini_action(bottom, "✕ ÇIKIŞ", self.animate_close, self.palette["MUTED"])

    def _sidebar_search(self, parent):
        height = round(36 * max(1, parent.winfo_fpixels("1i") / 96))
        canvas = tk.Canvas(parent, height=height, bg=parent.cget("bg"), cursor="hand2",
                           takefocus=True, highlightthickness=0, bd=0)
        canvas.pack(fill="x", padx=11, pady=(0, 6))
        hovered = False
        focused = False

        def draw(_event=None):
            width = canvas.winfo_width()
            canvas.delete("all")
            if width <= 2:
                return
            self._round_rect(canvas, 1, 1, width - 1, height - 1, 10,
                             fill=BUTTON_HOVER if hovered else BUTTON_BLUE,
                             outline="#a6d5fa" if focused else BUTTON_HOVER)
            canvas.create_text(width / 2, height / 2, text="Sayfa ara  ·  Ctrl+K",
                               fill=BUTTON_TEXT, font=("Segoe UI Semibold", 9))

        def set_hover(value):
            nonlocal hovered
            hovered = value
            draw()

        def set_focus(value):
            nonlocal focused
            focused = value
            draw()

        canvas.bind("<Configure>", draw)
        canvas.bind("<Enter>", lambda _e: set_hover(True))
        canvas.bind("<Leave>", lambda _e: set_hover(False))
        canvas.bind("<FocusIn>", lambda _e: set_focus(True))
        canvas.bind("<FocusOut>", lambda _e: set_focus(False))
        for trigger in ("<ButtonRelease-1>", "<Return>", "<space>"):
            canvas.bind(trigger, self.release_ui.search)

    def _mini_action(self, parent, text, command, color):
        upper_text = text.upper()
        brand_image = None
        if "NVIDIA" in upper_text:
            brand_image = self._load_nvidia_icon()
        elif "AMD" in upper_text:
            brand_image = self._load_amd_icon()
        elif "INTEL MAKSİMUM" in upper_text:
            brand_image = self._load_intel_icon()

        base_bg = BUTTON_BLUE
        hover_bg = BUTTON_HOVER
        border = BUTTON_HOVER
        color = "#d5e7ff"
        button = RoundedPanel(parent, base_bg, border, cursor="hand2", takefocus=True)
        button.pack(fill="x", pady=4)
        row = button.body
        row.pack_configure(padx=11, pady=7)

        widgets = [button, button.backdrop, row]
        if brand_image is not None:
            size = max(40, brand_image.width())
            icon = tk.Label(row, image=brand_image, bg=base_bg, width=size, height=size, bd=0)
            icon.image = brand_image
            icon.pack(side="left", padx=(0, 9))
            widgets.append(icon)
        else:
            bubble = tk.Canvas(row, width=24, height=24, bg=base_bg, highlightthickness=0, bd=0)
            self._round_rect(bubble, 2, 2, 22, 22, 10, fill=self._mix(color, base_bg, 0.72), outline=color, width=1)
            bubble.create_text(12, 12, text="›", fill=color, font=("Segoe UI Semibold", 10, "bold"))
            bubble.pack(side="left", padx=(0, 9))
            widgets.append(bubble)

        label = tk.Label(row, text=text, bg=base_bg, fg=BUTTON_TEXT, cursor="hand2", font=("Segoe UI Semibold", 9, "bold"), anchor="w")
        widgets.append(label)
        chevron = tk.Label(row, text="›", bg=base_bg, fg=color, cursor="hand2", font=("Segoe UI Semibold", 15, "bold"))
        chevron.pack(side="right")
        widgets.append(chevron)
        label.pack(side="left", fill="x", expand=True)

        def set_visual():
            hovered_widget = button.winfo_containing(button.winfo_pointerx(), button.winfo_pointery())
            hover = hovered_widget in widgets
            bg = hover_bg if hover else base_bg
            button.set_colors(bg, color if hover or button.focus_get() == button else border)
            for widget in widgets[3:]:
                widget.configure(bg=bg)

        self._bind_recursive(button, command)
        for widget in widgets:
            widget.bind("<Enter>", lambda _e: set_visual(), add="+")
            widget.bind("<Leave>", lambda _e: set_visual(), add="+")
        button.bind("<FocusIn>", lambda _e: set_visual())
        button.bind("<FocusOut>", lambda _e: set_visual())
        button.bind("<Return>", lambda _e: command())
        button.bind("<space>", lambda _e: command())
        return button

    def _theme_switch(self, parent):
        box = tk.Frame(parent, bg=self.palette["PANEL_2"], highlightbackground=self.palette["BORDER"], highlightthickness=1)
        box.pack(fill="x", padx=10, pady=(0, 8))
        tk.Label(box, text="GÖRÜNÜM", bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Segoe UI Semibold", 7, "bold")).pack(anchor="w", padx=9, pady=(6, 3))
        height = round(36 * max(1.0, box.winfo_fpixels("1i") / 96))
        seg = tk.Canvas(box, height=height, bg=self.palette["PANEL_2"], highlightthickness=0, bd=0, cursor="hand2")
        seg.pack(fill="x", padx=8, pady=(0, 8))
        options = (("dark", "Koyu", "☾"), ("light", "Açık", "☀"))

        background = _tk_rgb(seg, self.palette["PANEL_2"])
        track = _tk_rgb(seg, BUTTON_ACTIVE)
        accent = _tk_rgb(seg, BUTTON_HOVER)

        def draw(event):
            seg.delete("all")
            width, height = event.width, event.height
            half = width / 2
            if half < height:
                return
            index = 0 if self.theme_name == "dark" else 1
            data = _render_theme_selector(width, height, index, background, track, accent)
            seg.theme_image = tk.PhotoImage(master=seg, data=data, format="PPM")
            seg.create_image(0, 0, anchor="nw", image=seg.theme_image)
            for position, (key, label, symbol) in enumerate(options):
                active = self.theme_name == key
                seg.create_text(half * position + half / 2, height / 2, text=f"{symbol}  {label}",
                                fill=BUTTON_TEXT if active else "#d7e7ff", font=("Segoe UI Semibold", 8, "bold"))

        seg.bind("<Configure>", draw)

        def select(event):
            theme = "dark" if event.x < seg.winfo_width() / 2 else "light"
            if theme != self.theme_name:
                self.switch_theme(theme)

        seg.bind("<Button-1>", select)
        self._refresh_sidebar_layout()

    def _build_content(self):
        status_panel = RoundedPanel(self.content, self.palette["PANEL"], self.palette["BORDER"], radius=15)
        status_panel.grid(row=0, column=0, sticky="ew", pady=(0, 9))
        head = status_panel.body
        head.grid_columnconfigure(0, weight=1)
        status_box = tk.Frame(head, bg=self.palette["PANEL"])
        status_box.grid(row=0, column=0, sticky="ew", padx=13, pady=9)
        tk.Label(status_box, textvariable=self.status_var, bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI Semibold", 10, "bold")).pack(anchor="w")
        tk.Label(status_box, textvariable=self.verify_var, bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8)).pack(anchor="w", pady=(2, 0))
        self.main_progress = RoundedProgress(head, self.palette["SURFACE"], self.palette["ACCENT"])
        self.main_progress.grid(row=0, column=1, sticky="ew", padx=(8, 13), pady=14)
        head.grid_columnconfigure(1, weight=1)

        self.pages_holder = tk.Frame(self.content, bg=self.palette["BG"])
        self.pages_holder.grid(row=1, column=0, sticky="nsew")
        self.pages = {}
        self._page_builders = {
            "dashboard": self._build_dashboard_page,
            "gaming": self._build_gaming_page,
            "windows": self._build_windows_page,
            "drivers": self._build_driver_page,
            "tools": self._build_tools_page,
            "vpn": self._build_vpn_page,
            "smartscan": self._build_smart_scan_page,
            "diskinfo": self._build_diskinfo_page,
            "v50": self._build_v50_page,
            "toolbox": self._build_toolbox_page,
            "tweak100": self._build_tweak100_page,
            "xmp": self._build_xmp_page,
            "restore": self._build_restore_page,
            "logs": self._build_logs_page,
            "about": lambda: self.release_ui.build_about(APP_NAME, VERSION_LABEL, AUTHOR),
        }
        self.show_page(self.current_page, animate=False)

    PAGE_TITLES = {
            "dashboard": "Kontrol Merkezi",
            "gaming": "Oyun Modu",
            "windows": "Windows Ayarları",
            "drivers": "Sürücü Merkezi",
            "tools": "Performans Araçları",
            "vpn": "VPN",
            "smartscan": "Sistemi Tara",
            "diskinfo": "T-Booster Disk Info",
            "v50": "T-Booster FPS LAB",
            "toolbox": "Araç Kutusu",
            "tweak100": "T-Booster 200 Tweak Paketi",
            "xmp": "D.O.C.P. / XMP Asistanı",
            "restore": "Geri Alma Merkezi",
            "logs": "İşlem Günlüğü",
            "about": "Uygulama ve Krediler",
    }

    def _get_page(self, page_name):
        if page_name not in self.pages:
            self.pages[page_name] = self._page_builders[page_name]()
        return self.pages[page_name]

    def show_page(self, page_name, animate=True):
        page = self._get_page(page_name)
        self.current_page = page_name
        self.page_title_var.set(self.PAGE_TITLES[page_name])
        self.release_ui.refresh_favorites()
        animate = animate and not self.root.reduced_motion
        for renderer in list(getattr(self, "sidebar_renderers", [])):
            try:
                renderer()
            except Exception:
                pass
        for other_page in self.pages.values():
            if other_page is not page:
                other_page.place_forget()
        start_x = 18 if animate else 0
        page.place(x=start_x, y=0, relwidth=1, relheight=1)
        if animate:
            steps = 10
            state = {"step": 0}
            def slide():
                if not page.winfo_exists() or self.current_page != page_name:
                    return
                state["step"] += 1
                ratio = min(1.0, state["step"] / steps)
                eased = 1 - (1 - ratio) ** 3  # ease-out cubic, matches the window fade-in
                x = round(start_x * (1 - eased))
                page.place_configure(x=x)
                if ratio < 1.0:
                    self.root.after(8, slide)
            slide()

    def _page(self): return tk.Frame(self.pages_holder, bg=self.palette["BG"])

    def _build_vpn_page(self):
        page = self._page()
        card, body = self._glass_card(page, "VPN", "GEÇİCİ OTURUM")
        card.pack(fill="x")
        self.action_button(body, "", self.goodbyedpi.toggle,
                           textvariable=self.goodbyedpi.label).pack(anchor="w")
        return page

    def _glass_card(self, parent, title, subtitle=""):
        outer = RoundedPanel(parent, self.palette["PANEL"], self.palette["BORDER"], radius=15)
        frame = outer.body
        top = tk.Frame(frame, bg=self.palette["PANEL"])
        top.pack(fill="x", padx=14, pady=(11, 7))
        accent_bar = self._card_accent(top, self.palette["ACCENT"], 4, 22)
        accent_bar.pack(side="left", padx=(0, 9))
        tk.Label(top, text=title, bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI Semibold", 10, "bold")).pack(side="left")
        if subtitle:
            tk.Label(top, text=subtitle, bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 7)).pack(side="right")
        tk.Frame(frame, bg=self.palette["BORDER"], height=1).pack(fill="x", padx=14)
        body = tk.Frame(frame, bg=self.palette["PANEL"])
        body.pack(fill="both", expand=True, padx=14, pady=(10, 13))
        return outer, body


    def _card_accent(self, parent, color, width, height):
        accent = tk.Canvas(parent, bg=parent.cget("bg"), width=width, height=height,
                           bd=0, highlightthickness=0)
        self._round_rect(accent, 0, 0, width, height, min(width, height) / 2,
                         fill=color, outline="")
        return accent

    def _info_card(self, parent, icon, title, variable, accent):
        card = RoundedPanel(parent, self.palette["PANEL_2"], self.palette["BORDER"], radius=11)
        pad = card.body
        pad.pack_configure(padx=12, pady=9)
        head = tk.Frame(pad, bg=self.palette["PANEL_2"])
        head.pack(fill="x")
        chip = RoundedPanel(head, self.palette["PANEL"], radius=8, width=28, height=28)
        chip.pack(side="left")
        chip.pack_propagate(False)
        tk.Label(chip.body, text=icon, bg=self.palette["PANEL"], fg=accent, font=("Segoe UI Emoji", 11)).pack(expand=True)
        tk.Label(head, text=title, bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Segoe UI Semibold", 8, "bold")).pack(side="left", padx=(8, 0))
        tk.Label(pad, textvariable=variable, bg=self.palette["PANEL_2"], fg=self.palette["TEXT"], font=("Segoe UI", 9), wraplength=520, justify="left", anchor="w").pack(fill="x", pady=(6, 0))
        return card

    def _metric_card(self, parent, title, key, accent):
        outer = RoundedPanel(parent, self.palette["PANEL_2"], self.palette["BORDER"], radius=12)
        card = outer.body
        self._card_accent(card, accent, 38, 3).pack(anchor="w", padx=11, pady=(3, 0))
        top = tk.Frame(card, bg=card.cget("bg"))
        top.pack(fill="x", padx=11, pady=(9, 2))
        tk.Label(top, text=title, bg=card.cget("bg"), fg=self.palette["TEXT"], font=("Segoe UI Semibold", 9, "bold")).pack(side="left")
        tk.Label(top, text="● CANLI", bg=card.cget("bg"), fg=accent, font=("Segoe UI", 7, "bold")).pack(side="right")
        value = tk.Label(
            card,
            textvariable=self.metric_vars[key],
            bg=card.cget("bg"),
            fg=self.palette["TEXT"],
            font=("Segoe UI Semibold", 10, "bold"),
            justify="left",
            anchor="w",
            wraplength=300,
        )
        value.pack(fill="x", padx=11, pady=(5, 8))
        progress = RoundedProgress(card, self.palette["SURFACE"], self.palette["ACCENT"])
        progress.pack(fill="x", padx=11, pady=(0, 10))
        self.metric_progress[key] = progress
        return outer

    def _build_smart_scan_page(self):
        page, body = self._scroll_page("AKILLI SİSTEM TARAMA", "MONİTÖR • OYUN ALGILAMA • TEK TUŞ RAPOR", "smartscan")
        intro = tk.Frame(body, bg=self.palette["GLASS"], highlightbackground=self.palette["ACCENT"], highlightthickness=1)
        intro.pack(fill="x", pady=(0, 10))
        tk.Label(intro, text="⚡ T-BOOSTER AKILLI KONTROL MERKEZİ", bg=self.palette["GLASS"], fg=self.palette["ACCENT"], font=("Segoe UI Semibold", 11, "bold")).pack(anchor="w", padx=14, pady=(11, 3))
        tk.Label(
            intro,
            text="Monitörün aktif çözünürlük ve Hz değerini kontrol eder; Roblox, Valorant, CS2, Minecraft ve Fortnite'ı otomatik bulur. XMP/RAM hızı, yanlış Hz, disk doluluğu, TRIM, güç planı, sürücü tarihi ve hibrit GPU tercihini tek raporda gösterir.",
            bg=self.palette["GLASS"], fg=self.palette["MUTED"], font=("Segoe UI", 9), wraplength=850, justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 8))
        self._mini_action(intro, "🔎 TÜMÜNÜ YENİDEN TARA", self.start_smart_scan, self.palette["ACCENT"])
        tk.Label(intro, textvariable=self.smart_scan_status_var, bg=self.palette["GLASS"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=840, justify="left").pack(anchor="w", padx=14, pady=(2, 12))

        monitor_outer, monitor_body = self._glass_card(body, "MONİTÖR KONTROLÜ", "ÇÖZÜNÜRLÜK / AKTİF HZ / DESTEKLENEN HZ")
        monitor_outer.pack(fill="x", pady=8)
        self.monitor_cards_body = monitor_body

        game_outer, game_body = self._glass_card(body, "OTOMATİK OYUN ALGILAMA", "KARTA BASARAK EXE'Yİ T-BOOSTER İÇİN SEÇ")
        game_outer.pack(fill="x", pady=8)
        self.game_cards_body = game_body

        check_outer, check_body = self._glass_card(body, "TEK TUŞ SİSTEM KONTROLÜ", "YEŞİL / SARI / KIRMIZI RAPOR")
        check_outer.pack(fill="x", pady=8)
        self.system_check_body = check_body

        self._render_monitor_cards(self.monitor_results)
        self._render_game_cards(self.detected_games)
        self._render_system_checks(self.system_check_results)
        return page

    def open_advanced_display_settings(self):
        try:
            if hasattr(os, "startfile"):
                os.startfile("ms-settings:display-advanced")
            else:
                subprocess.Popen(["explorer.exe", "ms-settings:display-advanced"])
            self.status_var.set("Windows gelişmiş görüntü ayarları açıldı.")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Görüntü ayarları açılamadı:\n{exc}", parent=self.root)

    def start_smart_scan(self):
        if self.smart_scan_busy:
            self.smart_scan_status_var.set("Tarama zaten devam ediyor…")
            return
        self.smart_scan_busy = True
        self.smart_scan_status_var.set("Monitör, oyun yolları ve sistem ayarları taranıyor…")
        self.status_var.set("T-Booster Akıllı Sistem Taraması çalışıyor…")
        threading.Thread(target=self._smart_scan_worker, daemon=True).start()

    def _smart_scan_worker(self):
        try:
            monitors = collect_monitor_info()
            games = detect_installed_games()
            xmp = memory_profile_info()
            checks = collect_one_click_checks(monitors, games, xmp)
            self.events.put(("smart_scan_done", {"monitors": monitors, "games": games, "xmp": xmp, "checks": checks}))
        except Exception as exc:
            core.log_line(traceback.format_exc())
            self.events.put(("smart_scan_error", str(exc)))

    def _clear_dynamic_body(self, body):
        if body is None or not body.winfo_exists():
            return False
        for child in body.winfo_children():
            child.destroy()
        return True

    def _render_monitor_cards(self, monitors):
        body = self.monitor_cards_body
        if not self._clear_dynamic_body(body):
            return
        if not monitors:
            tk.Label(body, text="Aktif monitör bilgisi henüz okunmadı.", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 9), pady=10).pack(fill="x")
            self._mini_action(body, "🖥 GELİŞMİŞ GÖRÜNTÜ AYARLARINI AÇ", self.open_advanced_display_settings, self.palette["ACCENT_2"])
            return
        for index, monitor in enumerate(monitors, start=1):
            bad = bool(monitor.get("underclocked"))
            accent = self.palette["RED"] if bad else self.palette["GREEN"]
            card = tk.Frame(body, bg=self.palette["PANEL_2"], highlightbackground=accent, highlightthickness=1)
            card.pack(fill="x", pady=5)
            left = tk.Frame(card, bg=self.palette["PANEL_2"])
            left.pack(side="left", fill="x", expand=True, padx=12, pady=10)
            tk.Label(left, text=f"🖥 {monitor.get('name') or f'Monitör {index}'}", bg=self.palette["PANEL_2"], fg=self.palette["TEXT"], font=("Segoe UI Semibold", 10, "bold")).pack(anchor="w")
            resolution = f"{monitor.get('width') or '?'} × {monitor.get('height') or '?'}"
            current_hz = monitor.get("current_hz") or "?"
            max_hz = monitor.get("max_hz") or monitor.get("max_overall_hz") or "?"
            detail = f"Aktif: {resolution} @ {current_hz} Hz  •  Aynı çözünürlükte desteklenen en yüksek: {max_hz} Hz"
            tk.Label(left, text=detail, bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Segoe UI", 9), wraplength=700, justify="left").pack(anchor="w", pady=(3, 0))
            tk.Label(card, text="YANLIŞ HZ" if bad else "HZ UYGUN", bg=self.palette["PANEL_2"], fg=accent, font=("Segoe UI Semibold", 9, "bold"), padx=10).pack(side="right", padx=10)
        self._mini_action(body, "🖥 GELİŞMİŞ GÖRÜNTÜ AYARLARINI AÇ", self.open_advanced_display_settings, self.palette["ACCENT_2"])

    def _select_detected_game(self, game, show_message=True):
        path = str(game.get("path") or "")
        if not path or not Path(path).is_file():
            if show_message:
                messagebox.showwarning("Oyun Bulunamadı", f"{game.get('name')} için kullanılabilir EXE bulunamadı.", parent=self.root)
            return False
        self.game_exe_var.set(path)
        self.game_status_var.set(f"Otomatik seçildi: {game.get('name')} — {Path(path).name}")
        self.status_var.set(f"{game.get('name')} T-Booster oyun araçları için seçildi.")
        self._append_log(f"OTOMATİK OYUN SEÇİMİ: {game.get('name')} | {path}")
        if show_message:
            messagebox.showinfo("Oyun Seçildi", f"{game.get('name')} T-Booster için seçildi.\n\n{path}", parent=self.root)
        return True

    def _open_detected_game(self, game):
        if not game.get("found"):
            messagebox.showwarning("Oyun Bulunamadı", f"{game.get('name')} bu bilgisayarda otomatik bulunamadı.", parent=self.root)
            return
        target = str(game.get("launch_target") or game.get("path") or "")
        try:
            self._select_detected_game(game, show_message=False)
            if game.get("launch_kind") == "uri":
                os.startfile(target)
            elif Path(target).is_file():
                subprocess.Popen([target], cwd=str(Path(target).parent))
            else:
                raise FileNotFoundError(target)
            self.status_var.set(f"{game.get('name')} başlatılıyor…")
            self._append_log(f"OYUN BAŞLATILDI: {game.get('name')} | {target}")
        except Exception as exc:
            messagebox.showerror("Oyun Başlatılamadı", f"{game.get('name')} açılamadı:\n{exc}", parent=self.root)

    def _render_game_cards(self, games):
        body = self.game_cards_body
        if not self._clear_dynamic_body(body):
            return
        if not games:
            tk.Label(body, text="Oyun taraması henüz tamamlanmadı.", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 9), pady=10).pack(fill="x")
            return
        grid = tk.Frame(body, bg=self.palette["PANEL"])
        grid.pack(fill="x")
        for column in range(2):
            grid.grid_columnconfigure(column, weight=1, uniform="games")
        for index, game in enumerate(games):
            found = bool(game.get("found"))
            accent = self.palette.get(str(game.get("accent") or "ACCENT"), self.palette["ACCENT"])
            if not found:
                accent = self.palette["MUTED"]
            card = tk.Frame(grid, bg=self.palette["PANEL_2"], highlightbackground=accent, highlightthickness=1)
            card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=(0 if index % 2 == 0 else 5, 5 if index % 2 == 0 else 0), pady=5)

            top = tk.Frame(card, bg=self.palette["PANEL_2"])
            top.pack(fill="x", padx=10, pady=(10, 5))

            icon_wrap = tk.Frame(
                top,
                bg=self.palette["ICON_BG"],
                highlightthickness=1,
                highlightbackground=self._mix(accent, self.palette["BORDER"], 0.35),
                width=42,
                height=42,
            )
            icon_wrap.pack(side="left", padx=(0, 9))
            icon_wrap.pack_propagate(False)
            game_img = self._load_game_card_icon(game.get("id"), size=24)
            if game_img:
                icon = tk.Label(icon_wrap, image=game_img, bg=self.palette["ICON_BG"], bd=0)
                icon.image = game_img
            else:
                fallback_text = str(game.get("icon") or "?")
                if len(fallback_text) > 2:
                    fallback_text = fallback_text[:2]
                icon = tk.Label(icon_wrap, text=fallback_text, bg=self.palette["ICON_BG"], fg=accent, font=("Segoe UI Black", 10, "bold"), bd=0)
            icon.pack(expand=True)

            labels = tk.Frame(top, bg=self.palette["PANEL_2"])
            labels.pack(side="left", fill="x", expand=True)
            tk.Label(labels, text=str(game.get("name")), bg=self.palette["PANEL_2"], fg=self.palette["TEXT"], font=("Segoe UI Semibold", 10, "bold")).pack(anchor="w")
            state_text = "ÇALIŞIYOR" if game.get("running") else ("BULUNDU" if found else "BULUNAMADI")
            tk.Label(labels, text=state_text, bg=self.palette["PANEL_2"], fg=self.palette["GREEN"] if found else self.palette["RED"], font=("Segoe UI", 8, "bold")).pack(anchor="w")
            tk.Label(card, text=str(game.get("path") or "Kurulum yolu bulunamadı"), bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Consolas", 7), wraplength=320, justify="left").pack(anchor="w", fill="x", padx=10, pady=(0, 7))

            actions = tk.Frame(card, bg=self.palette["PANEL_2"])
            actions.pack(fill="x", padx=10, pady=(0, 10))
            state = "normal" if found else "disabled"
            self.action_button(actions, "T-BOOSTER İÇİN SEÇ",
                               lambda item=game: self._select_detected_game(item),
                               state=state).pack(side="left", fill="x", expand=True, padx=(0, 4))
            self.action_button(actions, "AÇ", lambda item=game: self._open_detected_game(item),
                               state=state).pack(side="left")

    def _render_system_checks(self, checks):
        body = self.system_check_body
        if not self._clear_dynamic_body(body):
            return
        if not checks:
            tk.Label(body, text="Tek tuş sistem kontrolü henüz çalıştırılmadı.", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 9), pady=10).pack(fill="x")
            return
        colors = {"good": self.palette["GREEN"], "warning": self.palette["GOLD"], "bad": self.palette["RED"], "unknown": self.palette["MUTED"]}
        symbols = {"good": "✓", "warning": "!", "bad": "✕", "unknown": "?"}
        bad_count = sum(1 for item in checks if item.get("level") == "bad")
        warning_count = sum(1 for item in checks if item.get("level") == "warning")
        summary_color = self.palette["RED"] if bad_count else (self.palette["GOLD"] if warning_count else self.palette["GREEN"])
        tk.Label(body, text=f"SONUÇ: {bad_count} KRİTİK • {warning_count} UYARI • {len(checks) - bad_count - warning_count} NORMAL/BİLGİ", bg=self.palette["GLASS"], fg=summary_color, font=("Segoe UI Semibold", 10, "bold"), padx=12, pady=9).pack(fill="x", pady=(0, 7))
        for item in checks:
            level = str(item.get("level") or "unknown")
            color = colors.get(level, self.palette["MUTED"])
            row = tk.Frame(body, bg=self.palette["PANEL_2"], highlightbackground=color, highlightthickness=1)
            row.pack(fill="x", pady=4)
            tk.Label(row, text=symbols.get(level, "?"), bg=self.palette["PANEL_2"], fg=color, font=("Segoe UI Black", 13, "bold"), width=3).pack(side="left", padx=(7, 2), pady=9)
            holder = tk.Frame(row, bg=self.palette["PANEL_2"])
            holder.pack(side="left", fill="x", expand=True, padx=(0, 10), pady=8)
            tk.Label(holder, text=str(item.get("title") or "Kontrol"), bg=self.palette["PANEL_2"], fg=self.palette["TEXT"], font=("Segoe UI Semibold", 9, "bold")).pack(anchor="w")
            tk.Label(holder, text=str(item.get("detail") or ""), bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Segoe UI", 8), wraplength=790, justify="left").pack(anchor="w", pady=(2, 0))

    def _build_dashboard_page(self):
        page, body = self._scroll_page("KONTROL MERKEZİ", "BOOST VE KURTARMA", "dashboard")

        stamp_panel = RoundedPanel(body, self.palette["GLASS"], self.palette["ACCENT"], radius=15)
        stamp_panel.pack(fill="x", pady=(0, 11))
        stamp = stamp_panel.body
        strip = self._card_accent(stamp, self.palette["ACCENT"], 4, 30)
        strip.pack(side="left", padx=(5, 0))
        badge = RoundedPanel(stamp, self.palette["PANEL_2"], radius=11)
        badge.pack(side="right", padx=(6, 8))
        tk.Label(badge.body, text=VERSION_LABEL, bg=self.palette["PANEL_2"], fg=self.palette["TEXT"],
                 font=("Segoe UI Semibold", 9, "bold"), padx=7, pady=3).pack()
        stamp_text = tk.Frame(stamp, bg=self.palette["GLASS"])
        stamp_text.pack(side="left", fill="x", expand=True, padx=(9, 4), pady=8)
        tk.Label(stamp_text, text="T-BOOSTER PERFORMANCE DASHBOARD", bg=self.palette["GLASS"], fg=self.palette["ACCENT"], font=("Segoe UI Semibold", 10, "bold")).pack(anchor="w")
        tk.Label(stamp_text, text="Boost, ölçüm, donanım analizi ve güvenli geri alma araçları tek merkezde.", bg=self.palette["GLASS"], fg=self.palette["MUTED"], font=("Segoe UI", 8)).pack(anchor="w", pady=(3, 0))

        top = tk.Frame(body, bg=self.palette["PANEL"])
        top.pack(fill="x")
        for column in range(2):
            top.grid_columnconfigure(column, weight=1, uniform="metrics")
        metrics = [
            ("🧠 CPU", "cpu", self.palette["ACCENT"]),
            ("🎮 GPU", "gpu", self.palette["ACCENT_2"]),
            ("💾 RAM", "ram", self.palette["GREEN"]),
            ("🗄 DİSK C", "disk", self.palette["GOLD"]),
        ]
        for index, (title, key, accent) in enumerate(metrics):
            row_index, column_index = divmod(index, 2)
            self._metric_card(top, title, key, accent).grid(
                row=row_index,
                column=column_index,
                sticky="nsew",
                padx=(0, 4) if column_index == 0 else (4, 0),
                pady=(0, 4) if row_index == 0 else (4, 0),
            )

        info_outer, info_card = self._glass_card(body, "SİSTEM BİLGİSİ", "BIOS • ANAKART • İŞLEMCİ • RAM • İŞLETİM SİSTEMİ")
        info_outer.pack(fill="x", pady=(12, 0))
        info_grid = tk.Frame(info_card, bg=self.palette["PANEL"])
        info_grid.pack(fill="x")
        for column in range(2):
            info_grid.grid_columnconfigure(column, weight=1, uniform="sysinfo")
        info_items = [
            ("🧾", "BIOS SÜRÜMÜ", self.hardware_vars["bios"], self.palette["ACCENT"]),
            ("🧩", "ANAKART MODELİ", self.hardware_vars["board"], self.palette["ACCENT_2"]),
            ("🧠", "İŞLEMCİ MODELİ", self.hardware_vars["cpu"], self.palette["GREEN"]),
            ("💾", "RAM KAPASİTESİ", self.hardware_vars["ram"], self.palette["GOLD"]),
            ("🪟", "İŞLETİM SİSTEMİ", self.hardware_vars["windows"], self.palette["RED"]),
        ]
        for index, (icon, title, variable, accent) in enumerate(info_items):
            row_index, column_index = divmod(index, 2)
            self._info_card(info_grid, icon, title, variable, accent).grid(
                row=row_index, column=column_index, sticky="nsew",
                padx=(0, 4) if column_index == 0 else (4, 0),
                pady=(0, 4) if row_index == 0 else (4, 0),
            )

        bottom = tk.Frame(body, bg=self.palette["PANEL"])
        bottom.pack(fill="both", expand=True, pady=(12, 0))
        bottom.grid_columnconfigure(0, weight=3)
        bottom.grid_columnconfigure(1, weight=2)
        bottom.grid_rowconfigure(0, weight=1)

        left_outer, left = self._glass_card(bottom, "BOOST VE KURTARMA", "TEK TIK")
        left_outer.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self._hero_action(left, "GERÇEK FPS MODU", "GPU tercihi, güç, Game Mode, DVR, MSI, TRIM, CPU/NVMe ve oyun algılama tek tuşta.", "performance", self.start_real_fps_mode)
        self._hero_action(left, "AKILLI BOOST", "Temel FPS, güç, oyun ve güvenli Windows ayarları.", "bolt", lambda: self.start_boost("smart"))
        self._hero_action(left, "ULTRA BOOST MAX", "200+ tweak, gelişmiş CPU/NVMe/oyun GPU/Ethernet katmanı ve donanım-uyumlu uygulama.", "rocket", lambda: self.start_boost("ultra"))
        self._hero_action(left, "SEÇİLİ AYARLARI UYGULA", "Yalnızca panelde açık olan seçenekleri uygular.", "check", self.start_apply_selected)
        self._hero_action(left, "NVIDIA MAKSİMUM PERFORMANS", "G-SYNC/VRR ve V-Sync kapalı; maksimum güç, en yüksek yenileme ve uygulama kontrollü 3D ayarı korunur.", "nvidia", self.start_nvidia_performance)
        self._hero_action(left, "AMD MAKSİMUM PERFORMANS", "Windows GPU/güç ön ayarını uygular ve AMD Software performans ekranını açar.", "amd", self.start_amd_performance)
        self._hero_action(left, "INTEL MAKSİMUM PERFORMANS", "Intel Graphics güç planını prize takılı kullanımda maksimum performansa alır; batarya ayarı korunur.", "intel", self.start_intel_performance)
        self._hero_action(left, "TÜM AYARLARI GERİ AL", "Windows/AMD/Intel güvenli ayarlarını ve NVIDIA profil yedeğini geri döndürür.", "restore", self.start_restore)

        right_outer, right = self._glass_card(bottom, "SİSTEM ÖZETİ", "ARKA PLANDA YÜKLENİR")
        right_outer.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        summary_rows = [
            ("Windows", self.hardware_vars["windows"], "🪟"),
            ("İşlemci", self.hardware_vars["cpu"], "🧠"),
            ("Anakart", self.hardware_vars["board"], "🧩"),
            ("Ekran Kartı", self.hardware_vars["gpu"], "🎮"),
            ("Bellek", self.hardware_vars["ram"], "💾"),
            ("Depolama", self.hardware_vars["storage"], "🗄"),
        ]
        for label, variable, icon in summary_rows:
            summary_card = RoundedPanel(right, self.palette["PANEL_2"], self.palette["BORDER"], radius=11)
            summary_card.pack(fill="x", pady=4)
            row = summary_card.body
            tk.Label(row, text=icon, bg=self.palette["PANEL_2"], fg=self.palette["ACCENT"], font=("Segoe UI Emoji", 12)).pack(side="left", padx=(10, 8), pady=8, anchor="n")
            text_box = tk.Frame(row, bg=self.palette["PANEL_2"])
            text_box.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=8)
            tk.Label(text_box, text=label, bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Segoe UI", 8)).pack(anchor="w")
            if label == "Depolama":
                storage_holder = tk.Frame(text_box, bg=self.palette["PANEL_2"])
                storage_holder.pack(fill="x", expand=True, pady=(2, 0))
                storage_text = tk.Text(
                    storage_holder,
                    height=8,
                    wrap="none",
                    bg=self.palette["PANEL_2"],
                    fg=self.palette["TEXT"],
                    insertbackground=self.palette["TEXT"],
                    font=("Consolas", 8),
                    relief="flat",
                    bd=0,
                    padx=0,
                    pady=0,
                    cursor="arrow",
                )
                xscroll = ttk.Scrollbar(storage_holder, orient="horizontal", command=storage_text.xview)
                storage_text.configure(xscrollcommand=xscroll.set)
                storage_text.pack(fill="x", expand=True)
                xscroll.pack(fill="x", pady=(4, 0))
                storage_text.insert("1.0", variable.get())
                storage_text.configure(state="disabled")
                self.storage_detail_text = storage_text
                tk.Label(
                    text_box,
                    text="Alt çubuğu sağa-sola sürükle. Yüzde yalnızca disk firmware'i gerçek kalan ömür verisi sağlarsa gösterilir; desteklenmeyen diskte yüzde uydurulmaz.",
                    bg=self.palette["PANEL_2"],
                    fg=self.palette["GOLD"],
                    font=("Segoe UI", 7),
                    wraplength=330,
                    justify="left",
                ).pack(anchor="w", pady=(4, 0))
            else:
                tk.Label(text_box, textvariable=variable, bg=self.palette["PANEL_2"], fg=self.palette["TEXT"], font=("Segoe UI Semibold", 9), wraplength=330, justify="left").pack(anchor="w")

        return page

    def _build_diskinfo_page(self):
        page, body = self._scroll_page(
            "T-BOOSTER DISK INFO",
            "GERÇEK SMART / NVME HEALTH",
            "diskinfo",
        )
        notice = tk.Frame(
            body,
            bg=self.palette["GLASS"],
            highlightbackground=self.palette["GREEN"],
            highlightthickness=1,
        )
        notice.pack(fill="x", pady=(0, 10))
        tk.Label(
            notice,
            text="✓ T-BOOSTER DİSK INFO — GERÇEK FIRMWARE SAĞLIK VERİSİ",
            bg=self.palette["GLASS"],
            fg=self.palette["GREEN"],
            font=("Segoe UI Semibold", 10, "bold"),
        ).pack(anchor="w", padx=12, pady=(10, 3))
        tk.Label(
            notice,
            text=(
                "NVMe disklerde standard SMART/Health Percentage Used alanı doğrudan okunur. "
                "SATA SSD'lerde üreticinin kalan ömür SMART niteliği kullanılır. "
                "HDD gerçek bir yüzde vermiyorsa sahte %100 üretilmez; SMART durumu ve kritik sektörler gösterilir."
            ),
            bg=self.palette["GLASS"],
            fg=self.palette["MUTED"],
            font=("Segoe UI", 8),
            wraplength=850,
            justify="left",
        ).pack(anchor="w", padx=12, pady=(0, 10))

        status_row = tk.Frame(body, bg=self.palette["PANEL"])
        status_row.pack(fill="x", pady=(0, 8))
        tk.Label(
            status_row,
            textvariable=self.disk_info_status_var,
            bg=self.palette["PANEL"],
            fg=self.palette["GOLD"],
            font=("Segoe UI Semibold", 9),
        ).pack(side="left", fill="x", expand=True)
        self.action_button(status_row, "↻ YENİLE", self.refresh_disk_info).pack(side="right")

        self.disk_info_body = tk.Frame(body, bg=self.palette["PANEL"])
        self.disk_info_body.pack(fill="both", expand=True)
        tk.Label(
            self.disk_info_body,
            text="SMART ve NVMe sağlık verileri hazırlanıyor…",
            bg=self.palette["PANEL"],
            fg=self.palette["MUTED"],
            font=("Segoe UI", 10),
            pady=24,
        ).pack(fill="x")
        existing = list(self.info.get("DisksDetailed") or [])
        if existing or self.info.get("DiskProbeComplete"):
            self.root.after(0, lambda rows=existing: self._render_disk_info(rows))
        return page

    def refresh_disk_info(self):
        self.disk_info_status_var.set("T-Booster Disk Info SMART verilerini yeniden okuyor…")
        self.status_var.set("Disk SMART / NVMe sağlık bilgileri yenileniyor…")
        self._start_hardware_probe()

    def _disk_health_color(self, disk):
        status = str(disk.get("health_status") or "").casefold()
        if "sorun" in status or "bad" in status:
            return self.palette["RED"]
        if "uyarı" in status or "warning" in status:
            return self.palette["GOLD"]
        if "sağlıklı" in status or "healthy" in status or "good" in status:
            return self.palette["GREEN"]
        return self.palette["MUTED"]

    def _render_disk_info(self, disks):
        self.disk_info_last = list(disks or [])
        body = self.disk_info_body
        if body is None or not body.winfo_exists():
            return
        for child in body.winfo_children():
            child.destroy()
        if not disks:
            self.disk_info_status_var.set("Disk SMART bilgisi okunamadı veya desteklenmiyor.")
            tk.Label(
                body,
                text="Disk bulunamadı ya da sürücü SMART verisini Windows'a açmıyor.",
                bg=self.palette["PANEL"],
                fg=self.palette["MUTED"],
                font=("Segoe UI", 10),
                pady=24,
            ).pack(fill="x")
            return

        self.disk_info_status_var.set(f"{len(disks)} fiziksel disk algılandı — gerçek sağlık kaynağı kartlarda yazıyor.")
        for position, disk in enumerate(disks, start=1):
            accent = self._disk_health_color(disk)
            card = tk.Frame(
                body,
                bg=self.palette["PANEL_2"],
                highlightbackground=accent,
                highlightthickness=1,
            )
            card.pack(fill="x", pady=7)
            top = tk.Frame(card, bg=self.palette["PANEL_2"])
            top.pack(fill="x", padx=12, pady=(10, 6))
            model = str(disk.get("model") or f"Disk {position}")
            tk.Label(
                top,
                text=f"DİSK {disk.get('index') if disk.get('index') is not None else position}  •  {model}",
                bg=self.palette["PANEL_2"],
                fg=self.palette["TEXT"],
                font=("Segoe UI Semibold", 11, "bold"),
                anchor="w",
            ).pack(side="left", fill="x", expand=True)
            tk.Label(
                top,
                text=str(disk.get("health_source") or "SMART kaynağı bilinmiyor"),
                bg=self.palette["PANEL_2"],
                fg=self.palette["MUTED"],
                font=("Segoe UI", 8),
            ).pack(side="right")

            content = tk.Frame(card, bg=self.palette["PANEL_2"])
            content.pack(fill="both", expand=True, padx=12, pady=(0, 12))
            badge = tk.Frame(
                content,
                bg=self.palette["SURFACE"],
                width=142,
                highlightbackground=accent,
                highlightthickness=1,
            )
            badge.pack(side="left", fill="y", padx=(0, 10))
            badge.pack_propagate(False)
            health = disk.get("health_percent")
            health_text = f"%{int(health)}" if health is not None else "SMART"
            tk.Label(
                badge,
                text=health_text,
                bg=self.palette["SURFACE"],
                fg=accent,
                font=("Segoe UI Black", 22, "bold"),
            ).pack(pady=(16, 1))
            tk.Label(
                badge,
                text=str(disk.get("health_status") or "Bilinmiyor"),
                bg=self.palette["SURFACE"],
                fg=self.palette["TEXT"],
                font=("Segoe UI Semibold", 10, "bold"),
            ).pack()
            temp = disk.get("temperature")
            tk.Label(
                badge,
                text=(f"{temp}°C" if temp is not None else "— °C"),
                bg=self.palette["SURFACE"],
                fg=self.palette["ACCENT_2"],
                font=("Segoe UI Semibold", 11),
            ).pack(pady=(8, 4))
            tk.Label(
                badge,
                text="Gerçek kalan ömür" if health is not None else "Tahmini yüzde gösterilmez",
                bg=self.palette["SURFACE"],
                fg=self.palette["MUTED"],
                font=("Segoe UI", 7),
                wraplength=120,
                justify="center",
            ).pack(pady=(0, 10))

            detail_holder = tk.Frame(content, bg=self.palette["PANEL_2"])
            detail_holder.pack(side="left", fill="both", expand=True)
            detail_holder.grid_rowconfigure(0, weight=1)
            detail_holder.grid_columnconfigure(0, weight=1)
            detail_text = tk.Text(
                detail_holder,
                height=12,
                wrap="none",
                bg=self.palette["SURFACE"],
                fg=self.palette["TEXT"],
                insertbackground=self.palette["TEXT"],
                font=("Consolas", 9),
                relief="flat",
                bd=0,
                padx=10,
                pady=8,
                cursor="arrow",
            )
            xscroll = ttk.Scrollbar(detail_holder, orient="horizontal", command=detail_text.xview)
            yscroll = ttk.Scrollbar(detail_holder, orient="vertical", command=detail_text.yview)
            detail_text.configure(xscrollcommand=xscroll.set, yscrollcommand=yscroll.set)
            detail_text.grid(row=0, column=0, sticky="nsew")
            yscroll.grid(row=0, column=1, sticky="ns")
            xscroll.grid(row=1, column=0, sticky="ew")
            detail_text.insert("1.0", "\n".join(str(line) for line in (disk.get("summary_lines") or [])))
            detail_text.configure(state="disabled")

        self._refresh_sidebar_layout()

    def _hero_action(self, parent, title, subtitle, icon_name, command):
        accent = "#b4dcfb"
        card = RoundedPanel(parent, BUTTON_BLUE, BUTTON_HOVER, radius=13, cursor="hand2")
        card.pack(fill="x", pady=4)
        row = card.body
        row.pack_configure(padx=13, pady=10)
        row.grid_columnconfigure(1, weight=1)

        brands = {"nvidia": self._load_nvidia_icon, "amd": self._load_amd_icon, "intel": self._load_intel_icon}
        if icon_name in brands:
            image = brands[icon_name]()
            icon = tk.Label(row, image=image, text=icon_name.upper() if image is None else "",
                            bg=BUTTON_BLUE, fg=BUTTON_TEXT, bd=0)
            icon.image = image
        else:
            size = min(38, round(25 * max(1.0, row.winfo_fpixels("1i") / 96)))
            image = self._load_ui_icon(icon_name, size, accent)
            icon = tk.Label(row, image=image, bg=BUTTON_BLUE, width=size + 7, bd=0)
        icon.grid(row=0, column=0, padx=(0, 9))

        texts = tk.Frame(row, bg=BUTTON_BLUE)
        texts.grid(row=0, column=1, sticky="ew")
        title_label = tk.Label(texts, text=title, bg=BUTTON_BLUE, fg=BUTTON_TEXT, wraplength=170,
                               font=("Segoe UI Semibold", 9, "bold"), anchor="w", justify="left")
        title_label.pack(fill="x")
        sub_label = tk.Label(texts, text=subtitle, bg=BUTTON_BLUE, fg="#d7e7ff", wraplength=170,
                             font=("Segoe UI", 8), justify="left", anchor="w")
        sub_label.pack(fill="x", pady=(2, 0))

        def wrap_text(event):
            width = max(1, event.width - 4)
            if int(title_label.cget("wraplength")) != width:
                title_label.configure(wraplength=width)
                sub_label.configure(wraplength=width)

        texts.bind("<Configure>", wrap_text)
        arrow = tk.Label(row, text="›", bg=BUTTON_BLUE, fg=accent, font=("Segoe UI Semibold", 14))
        arrow.grid(row=0, column=2, padx=(6, 0))
        widgets = (icon, texts, title_label, sub_label, arrow)

        def paint():
            hovered = card.winfo_containing(card.winfo_pointerx(), card.winfo_pointery()) in hit_targets
            color = BUTTON_HOVER if hovered else BUTTON_BLUE
            if color == card.fill:
                return
            card.set_colors(color, accent if hovered else BUTTON_HOVER)
            for widget in widgets:
                widget.configure(bg=color)

        self._bind_recursive(card, command)
        hit_targets = (card, card.backdrop, row, *widgets)
        for widget in hit_targets:
            widget.bind("<Enter>", lambda _e: paint(), add="+")
            widget.bind("<Leave>", lambda _e: paint(), add="+")
        return card

    def _toggle_row(self, parent, title, description, key, accent):
        variable = self.option_vars[key]
        row = tk.Frame(parent, bg=self.palette["PANEL_2"], highlightbackground=self.palette["BORDER"], highlightthickness=1, cursor="hand2")
        row.pack(fill="x", pady=4)
        meta = tk.Frame(row, bg=self.palette["PANEL_2"])
        meta.pack(side="left", fill="x", expand=True, padx=12, pady=10)
        tk.Label(meta, text=title, bg=self.palette["PANEL_2"], fg=self.palette["TEXT"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(meta, text=description, bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Segoe UI", 8), wraplength=610, justify="left").pack(anchor="w", pady=(2, 0))
        def maybe_warn_display_tweak():
            if variable.get() and key in {"fullscreen_opt_off", "mpo_off"}:
                messagebox.showwarning(
                    APP_NAME,
                    "Bu ayar bazı oyunlarda Alt-Tab yaparken kısa süreli siyah ekrana sebep olabilir.\n\n"
                    "Sorun yaşarsan Oyun Modu panelindeki 'ALT-TAB SİYAH EKRANI ONAR' düğmesi ile geri döndürebilirsin.",
                )
        toggle = AnimatedToggle(row, variable, self.palette["SURFACE"], self.palette["BORDER"], command=maybe_warn_display_tweak)
        toggle.pack(side="right", padx=14)
        self._bind_recursive(meta, lambda: (variable.set(not variable.get()), maybe_warn_display_tweak()))
        return row

    # ==================================================================
    # ARAÇ KUTUSU — 5 yeni özellik (tb_features.py)
    # ==================================================================
    def _tb_init_state(self):
        if getattr(self, "_tb_ready", False):
            return
        self._tb_ready = True
        self.tb_health_result = None
        self.tb_health_busy = False
        self.tb_temp_busy = False
        self.tb_temp_last_bytes = None
        self.tb_dns_busy = False
        self.tb_large_busy = False
        self.tb_large_cancel = threading.Event()
        self.tb_proc_busy = False
        self.tb_ring_canvas = None
        self.tb_health_items_body = None
        self.tb_temp_vars = {target["key"]: tk.BooleanVar(value=True) for target in tbf.temp_targets()}
        self.tb_recycle_var = tk.BooleanVar(value=False)
        self.tb_health_status_var = tk.StringVar(value="Puan hesaplanıyor…")
        self.tb_temp_status_var = tk.StringVar(value="Taramak için TARA'ya bas — yalnızca 1 günden eski dosyalar silinir.")
        self.tb_dns_status_var = tk.StringVar(value="DNS hız testi hazır.")
        self.tb_large_status_var = tk.StringVar(value="Bir klasör seç ve taramayı başlat (yalnızca listeler, hiçbir şey silmez).")
        self.tb_proc_status_var = tk.StringVar(value="Yenile'ye basarak RAM'i en çok kullanan uygulamaları listele.")
        self.tb_large_path_var = tk.StringVar(value=str(Path.home()))
        self.tb_large_min_var = tk.StringVar(value="100 MB")
        self.tb_wifi_busy = False
        self.tb_wifi_results = []
        self.tb_wifi_reveal = False
        self.tb_wifi_status_var = tk.StringVar(value="Kayıtlı Wi-Fi ağlarının şifrelerini görmek için tara.")
        self.tb_restore_busy = False
        self.tb_restore_desc_var = tk.StringVar(value="T-Booster Yedek Noktası")
        self.tb_restore_status_var = tk.StringVar(value="Değişiklik yapmadan önce bir geri yükleme noktası oluşturman önerilir.")
        self.tb_power_busy = False
        self.tb_power_status_var = tk.StringVar(value="Yenile'ye basarak güç planlarını listele.")
        self.tb_speed_busy = False
        self.tb_speed_status_var = tk.StringVar(value="İndirme, yükleme ve gecikmeyi ölçmek için testi başlat.")
        self.tb_battery_busy = False
        self.tb_battery_status_var = tk.StringVar(value="Rapor oluşturmak için butona bas (dizüstü bilgisayarlarda çalışır).")
        self.tb_dup_busy = False
        self.tb_dup_cancel = threading.Event()
        self.tb_dup_path_var = tk.StringVar(value=str(Path.home()))
        self.tb_dup_min_var = tk.StringVar(value="10 MB")
        self.tb_dup_status_var = tk.StringVar(value="Bir klasör seç ve taramayı başlat (yalnızca listeler, hiçbir şey silmez).")
        self.tb_conn_busy = False
        self.tb_conn_rows = []
        self.tb_conn_filter_var = tk.StringVar(value="Hepsi")
        self.tb_conn_status_var = tk.StringVar(value="Hangi uygulamanın nereye bağlı olduğunu görmek için yenile.")
        self.tb_hash_busy = False
        self.tb_hash_cancel = threading.Event()
        self.tb_hash_path_var = tk.StringVar(value="")
        self.tb_hash_expected_var = tk.StringVar(value="")
        self.tb_hash_status_var = tk.StringVar(value="Bir dosya seç; MD5, SHA-1 ve SHA-256 karmalarını hesaplar.")
        self.tb_sfc_busy = False
        self.tb_sfc_cancel = threading.Event()
        self.tb_sfc_progress = None
        self.tb_sfc_status_var = tk.StringVar(value="Windows sistem dosyalarının bütünlüğünü denetler.")
        self.tb_hosts_busy = False
        self.tb_hosts_path = ""
        self.tb_hosts_status_var = tk.StringVar(value="Hosts dosyası okunuyor…")
        # --- v1.1.0 ---
        self.tb_busy = set()
        self.tb_tabs = (("bakim", "Bakım"), ("disk", "Disk & Dosya"), ("perf", "Performans"), ("ag", "Ağ"), ("guvenlik", "Güvenlik & Sistem"))
        self.tb_active_tab = "bakim"
        self.tb_groups = {}
        self.tb_tabbar = None
        self.tb_tab_hit = []
        self.tb_fs_path_var = tk.StringVar(value=str(Path.home()))
        self.tb_fs_status_var = tk.StringVar(value="Bir klasör seç ve analizi başlat; alt klasörlerin boyutlarını sıralar.")
        self.tb_fs_cancel = threading.Event()
        self.tb_fs_rows = []
        self.tb_priv_vars = {t["key"]: tk.BooleanVar(value=True) for t in tbf.privacy_targets()}
        self.tb_priv_status_var = tk.StringVar(value="TARA ile neyin silineceğini önceden görebilirsin.")
        self.tb_prog_rows = []
        self.tb_prog_filter_var = tk.StringVar(value="")
        self.tb_prog_filter_var.trace_add("write", lambda *_a: self._tb_render_programs())
        self.tb_prog_status_var = tk.StringVar(value="Yüklü programlar okunuyor…")
        self.tb_err_hours_var = tk.StringVar(value="24 saat")
        self.tb_err_groups = []
        self.tb_err_status_var = tk.StringVar(value="Son çökme, kilitlenme ve donanım hatalarını görmek için taramayı başlat.")
        self.tb_task_rows = []
        self.tb_task_status_var = tk.StringVar(value="Microsoft dışı zamanlanmış görevleri listelemek için yenile.")
        self.tb_lan_cancel = threading.Event()
        self.tb_lan_status_var = tk.StringVar(value="Yerel ağdaki cihazları bulmak için taramayı başlat.")
        self.tb_ping_host_var = tk.StringVar(value="1.1.1.1")
        self.tb_ping_cancel = threading.Event()
        self.tb_ping_status_var = tk.StringVar(value="Bir alan adı veya IP gir (örn. google.com).")
        self.tb_opt_drive_var = tk.StringVar(value="")
        self.tb_opt_cancel = threading.Event()
        self.tb_opt_status_var = tk.StringVar(value="Bir sürücü seçip optimizasyonu başlat.")
        self.tb_fix_status_var = tk.StringVar(value="Sorunu yaşadığın alanın düğmesine bas.")
        self.tb_upd_status_var = tk.StringVar(value="Yüklü güncellemeleri görmek için listele.")
        self.tb_trees = {}

    def _tb_tree(self, parent, key, columns, height):
        frame = tk.Frame(parent, bg=self.palette["PANEL"], highlightbackground=self._mix(self.palette["ACCENT"], self.palette["BORDER"], 0.6), highlightthickness=1)
        tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height, style="Neon.Treeview")
        for col_key, title, width, anchor in columns:
            tree.heading(col_key, text=title, anchor=anchor)
            tree.column(col_key, width=width, anchor=anchor, stretch=(col_key == columns[-1][0]))
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        tree.tag_configure("good", foreground=self.palette["GREEN"])
        tree.tag_configure("warn", foreground=self.palette["GOLD"])
        tree.tag_configure("bad", foreground=self.palette["RED"])
        tree.tag_configure("dim", foreground=self.palette["MUTED"])
        self.tb_trees[key] = tree
        return frame, tree

    def _tb_button_row(self, parent, buttons):
        row = tk.Frame(parent, bg=self.palette["PANEL"])
        row.pack(fill="x", pady=(6, 0))
        for text, command, color in buttons:
            cell = tk.Frame(row, bg=self.palette["PANEL"])
            cell.pack(side="left", fill="x", expand=True, padx=4)
            self._mini_action(cell, text, command, color)
        return row

    def _tb_toggle_row(self, parent, title, note, variable, accent):
        row = tk.Frame(parent, bg=self.palette["PANEL_2"], highlightbackground=self.palette["BORDER"], highlightthickness=1, cursor="hand2")
        row.pack(fill="x", pady=3)
        meta = tk.Frame(row, bg=self.palette["PANEL_2"])
        meta.pack(side="left", fill="x", expand=True, padx=12, pady=7)
        tk.Label(meta, text=title, bg=self.palette["PANEL_2"], fg=self.palette["TEXT"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(meta, text=note, bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Segoe UI", 8)).pack(anchor="w")
        AnimatedToggle(row, variable, self.palette["SURFACE"], self.palette["BORDER"]).pack(side="right", padx=12)
        self._bind_recursive(meta, lambda: variable.set(not variable.get()))
        return row

    def _build_toolbox_page(self):
        self._tb_init_state()
        page, body = self._scroll_page("ARAÇ KUTUSU", "26 ARAÇ • 5 KATEGORİ", "toolbox")
        groups = self._tb_make_groups(body)

        # ---- 1) Sistem sağlık puanı
        outer, card = self._glass_card(groups["bakim"], "SİSTEM SAĞLIK PUANI", "RAM • DİSK • AÇIK KALMA • BAŞLANGIÇ • TEMP")
        outer.pack(fill="x", pady=8)
        top = tk.Frame(card, bg=self.palette["PANEL"])
        top.pack(fill="x")
        size = round(150 * max(1.0, top.winfo_fpixels("1i") / 96))
        self.tb_ring_canvas = tk.Canvas(top, width=size, height=size, bg=self.palette["PANEL"], highlightthickness=0, bd=0)
        self.tb_ring_canvas.pack(side="left", padx=(0, 18))
        right = tk.Frame(top, bg=self.palette["PANEL"])
        right.pack(side="left", fill="both", expand=True)
        tk.Label(right, textvariable=self.tb_health_status_var, bg=self.palette["PANEL"], fg=self.palette["ACCENT"], font=("Segoe UI Semibold", 13, "bold"), anchor="w").pack(fill="x")
        self.tb_health_items_body = tk.Frame(right, bg=self.palette["PANEL"])
        self.tb_health_items_body.pack(fill="x", pady=(6, 0))
        self._tb_button_row(card, [("🔄 PUANI YENİLE", self.tb_start_health, self.palette["ACCENT"])])
        self._tb_render_health()

        # ---- 2) Geçici dosya temizleyici
        outer, card = self._glass_card(groups["bakim"], "GEÇİCİ DOSYA TEMİZLEYİCİ", "GÜVENLİ • YALNIZCA 1 GÜNDEN ESKİ DOSYALAR")
        outer.pack(fill="x", pady=8)
        for target in tbf.temp_targets():
            self._tb_toggle_row(card, target["label"], target["note"], self.tb_temp_vars[target["key"]], self.palette["GREEN"])
        self._tb_toggle_row(card, "Geri dönüşüm kutusunu boşalt", "Dikkat: geri dönüşüm kutusundaki dosyalar kalıcı silinir", self.tb_recycle_var, self.palette["RED"])
        tk.Label(card, textvariable=self.tb_temp_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", anchor="w").pack(fill="x", pady=(8, 0))
        self._tb_button_row(card, [
            ("🔎 TARA", self.tb_scan_temp, self.palette["ACCENT"]),
            ("🧹 SEÇİLİLERİ TEMİZLE", self.tb_clean_temp, self.palette["GREEN"]),
        ])

        # ---- 3) DNS & ağ hızlandırıcı
        outer, card = self._glass_card(groups["ag"], "DNS & AĞ HIZLANDIRICI", "ÖNBELLEK TEMİZLE • DNS HIZ TESTİ")
        outer.pack(fill="x", pady=8)
        self._tb_button_row(card, [
            ("🧹 DNS ÖNBELLEĞİNİ TEMİZLE", self.tb_flush_dns, self.palette["GREEN"]),
            ("📡 DNS HIZ TESTİ", self.tb_start_dns_test, self.palette["ACCENT"]),
            ("🌐 AĞ AYARLARINI AÇ", self.tb_open_network_settings, self.palette["ACCENT_2"]),
        ])
        frame, _tree = self._tb_tree(card, "dns", [
            ("name", "Sunucu", 150, "w"), ("ip", "Adres", 140, "w"), ("avg", "Ort. gecikme", 120, "e"),
            ("min", "En düşük", 100, "e"), ("ok", "Başarı", 90, "e"), ("note", "", 60, "w"),
        ], 5)
        frame.pack(fill="x", pady=(6, 4))
        tk.Label(card, textvariable=self.tb_dns_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", anchor="w").pack(fill="x")

        # ---- 4) Büyük dosya bulucu
        outer, card = self._glass_card(groups["disk"], "BÜYÜK DOSYA BULUCU", "YALNIZCA LİSTELER • HİÇBİR ŞEY SİLMEZ")
        outer.pack(fill="x", pady=8)
        picker = tk.Frame(card, bg=self.palette["PANEL"])
        picker.pack(fill="x")
        entry = tk.Entry(picker, textvariable=self.tb_large_path_var, bg=self.palette["PANEL_2"], fg=self.palette["TEXT"], insertbackground=self.palette["ACCENT"],
                         relief="flat", highlightthickness=1, highlightbackground=self.palette["BORDER"], highlightcolor=self.palette["ACCENT"], font=("Segoe UI", 10))
        entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        size_box = ttk.Combobox(picker, textvariable=self.tb_large_min_var, values=["50 MB", "100 MB", "250 MB", "500 MB", "1 GB"], width=8, state="readonly")
        size_box.pack(side="left")
        self._tb_button_row(card, [
            ("📁 KLASÖR SEÇ", self.tb_pick_large_folder, self.palette["ACCENT_2"]),
            ("🔎 TARA", self.tb_start_large_scan, self.palette["ACCENT"]),
            ("⏹ DURDUR", self.tb_stop_large_scan, self.palette["RED"]),
        ])
        frame, tree = self._tb_tree(card, "large", [("size", "Boyut", 110, "e"), ("path", "Dosya yolu", 640, "w")], 6)
        frame.pack(fill="x", pady=(6, 4))
        tree.bind("<Double-1>", lambda _e: self.tb_open_selected_large())
        tk.Label(card, textvariable=self.tb_large_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [("📂 SEÇİLİ DOSYANIN KONUMUNU AÇ", self.tb_open_selected_large, self.palette["ACCENT"])])

        # ---- 5) Arka plan uygulama avcısı
        outer, card = self._glass_card(groups["perf"], "ARKA PLAN UYGULAMA AVCISI", "RAM'İ EN ÇOK KULLANANLAR")
        outer.pack(fill="x", pady=8)
        frame, tree = self._tb_tree(card, "proc", [
            ("name", "Uygulama", 210, "w"), ("pid", "PID", 70, "e"), ("mem", "RAM", 90, "e"), ("hint", "Öneri", 320, "w"),
        ], 8)
        frame.pack(fill="x", pady=(0, 4))
        tk.Label(card, textvariable=self.tb_proc_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [
            ("🔄 LİSTEYİ YENİLE", self.tb_refresh_processes, self.palette["ACCENT"]),
            ("⛔ SEÇİLİ UYGULAMAYI KAPAT", self.tb_end_selected_process, self.palette["RED"]),
        ])
        # ---- 6) Başlangıç uygulamaları (T-Booster'ın mevcut, daha kapsamlı
        # asistanına kısayol — burada ayrı/çakışan bir liste YENİDEN
        # yazılmıyor. Performans Araçları sayfasındaki asistan hem Run
        # kayıtlarını hem Başlangıç klasörünü kapsıyor, yayıncı/etki tahmini
        # yapıyor ve kapattığı her girdiyi geri alınabilir şekilde
        # yedekliyor; aynı işi ikinci, daha zayıf bir yöntemle burada tekrar
        # etmek iki farklı "açık/kapalı" kaynağı yaratıp kafa karıştırırdı.
        outer, card = self._glass_card(groups["perf"], "BAŞLANGIÇ UYGULAMALARI", "RUN KAYITLARI + BAŞLANGIÇ KLASÖRÜ, YEDEKLİ")
        outer.pack(fill="x", pady=8)
        tk.Label(
            card,
            text="Windows ile birlikte açılan uygulamaları listeler, yayıncı ve etki tahmini sunar. "
                 "Kapattığın her girdi yedeklenir, istediğin an geri açabilirsin. Sürücü ve güvenlik "
                 "girdileri korumalıdır.",
            bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 9),
            wraplength=820, justify="left", anchor="w",
        ).pack(fill="x", pady=(0, 6))
        tk.Label(card, textvariable=self.startup_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [
            ("🚦 BAŞLANGIÇ ASİSTANINI AÇ", self.open_startup_manager, self.palette["ACCENT"]),
        ])

        # ---- 7) Kayıtlı Wi-Fi şifreleri
        outer, card = self._glass_card(groups["guvenlik"], "KAYITLI WI-FI ŞİFRELERİ", "YALNIZCA BU BİLGİSAYARA KAYITLI AĞLAR")
        outer.pack(fill="x", pady=8)
        frame, tree = self._tb_tree(card, "wifi", [
            ("ssid", "Ağ adı (SSID)", 240, "w"), ("password", "Şifre", 260, "w"), ("note", "Not", 300, "w"),
        ], 6)
        frame.pack(fill="x", pady=(0, 4))
        tk.Label(card, textvariable=self.tb_wifi_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [
            ("📡 AĞLARI TARA", self.tb_start_wifi_scan, self.palette["ACCENT"]),
            ("👁 ŞİFRELERİ GÖSTER / GİZLE", self.tb_toggle_wifi_reveal, self.palette["ACCENT_2"]),
        ])

        # ---- 8) Sistem geri yükleme noktası
        outer, card = self._glass_card(groups["bakim"], "GERİ YÜKLEME NOKTASI OLUŞTUR", "WINDOWS SİSTEM GERİ YÜKLEME")
        outer.pack(fill="x", pady=8)
        entry = tk.Entry(card, textvariable=self.tb_restore_desc_var, bg=self.palette["PANEL_2"], fg=self.palette["TEXT"],
                         insertbackground=self.palette["ACCENT"], relief="flat", highlightthickness=1,
                         highlightbackground=self.palette["BORDER"], highlightcolor=self.palette["ACCENT"], font=("Segoe UI", 10))
        entry.pack(fill="x", ipady=6, pady=(0, 6))
        tk.Label(card, textvariable=self.tb_restore_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [
            ("🛡 GERİ YÜKLEME NOKTASI OLUŞTUR", self.tb_create_restore_point, self.palette["ACCENT"]),
        ])

        # ---- 9) Güç planı yöneticisi
        outer, card = self._glass_card(groups["perf"], "GÜÇ PLANI YÖNETİCİSİ", "DENGELİ • YÜKSEK PERFORMANS • GÜÇ TASARRUFU")
        outer.pack(fill="x", pady=8)
        frame, tree = self._tb_tree(card, "power", [("name", "Güç Planı", 400, "w"), ("status", "Durum", 160, "w")], 4)
        frame.pack(fill="x", pady=(0, 4))
        tk.Label(card, textvariable=self.tb_power_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [
            ("🔄 LİSTEYİ YENİLE", self.tb_refresh_power_plans, self.palette["ACCENT"]),
            ("⚡ SEÇİLİYİ AKTİF YAP", self.tb_activate_power_plan, self.palette["ACCENT_2"]),
        ])

        # ---- 10) İnternet hız testi
        outer, card = self._glass_card(groups["ag"], "İNTERNET HIZ TESTİ", "İNDİRME • YÜKLEME • GECİKME")
        outer.pack(fill="x", pady=8)
        tk.Label(card, textvariable=self.tb_speed_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", anchor="w").pack(fill="x", pady=(0, 6))
        self._tb_button_row(card, [
            ("🚀 HIZ TESTİNİ BAŞLAT", self.tb_start_speed_test, self.palette["ACCENT"]),
        ])

        # ---- 11) Pil sağlığı raporu
        outer, card = self._glass_card(groups["perf"], "PİL SAĞLIĞI RAPORU", "TASARIM KAPASİTESİ VE DÖNGÜ SAYISI")
        outer.pack(fill="x", pady=8)
        tk.Label(card, textvariable=self.tb_battery_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", anchor="w").pack(fill="x", pady=(0, 6))
        self._tb_button_row(card, [
            ("🔋 PİL RAPORU OLUŞTUR", self.tb_start_battery_report, self.palette["ACCENT"]),
        ])

        # ---- 12) Yinelenen dosya bulucu
        outer, card = self._glass_card(groups["disk"], "YİNELENEN DOSYA BULUCU", "YALNIZCA LİSTELER • HİÇBİR ŞEY SİLMEZ")
        outer.pack(fill="x", pady=8)
        picker = tk.Frame(card, bg=self.palette["PANEL"])
        picker.pack(fill="x")
        self._tb_entry(picker, self.tb_dup_path_var).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        ttk.Combobox(picker, textvariable=self.tb_dup_min_var, values=["1 MB", "10 MB", "50 MB", "100 MB", "500 MB"], width=8, state="readonly").pack(side="left")
        self._tb_button_row(card, [
            ("📁 KLASÖR SEÇ", lambda: self._tb_pick_folder(self.tb_dup_path_var), self.palette["ACCENT_2"]),
            ("🔎 TARA", self.tb_start_dup_scan, self.palette["ACCENT"]),
            ("⏹ DURDUR", self.tb_stop_dup_scan, self.palette["RED"]),
        ])
        frame, tree = self._tb_tree(card, "dup", [("group", "Grup", 90, "w"), ("size", "Boyut", 80, "e"), ("path", "Dosya yolu", 560, "w")], 7)
        frame.pack(fill="x", pady=(6, 4))
        tree.bind("<Double-1>", lambda _e: self.tb_open_selected_dup())
        tk.Label(card, textvariable=self.tb_dup_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=700, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [("📂 SEÇİLİ DOSYANIN KONUMUNU AÇ", self.tb_open_selected_dup, self.palette["ACCENT"])])

        # ---- 13) Açık ağ bağlantıları
        outer, card = self._glass_card(groups["ag"], "AÇIK AĞ BAĞLANTILARI", "HANGİ UYGULAMA NEREYE BAĞLI • YALNIZCA OKUR")
        outer.pack(fill="x", pady=8)
        conn_filter = ttk.Combobox(card, textvariable=self.tb_conn_filter_var, values=["Hepsi", "Dinleyen portlar", "Kurulu bağlantılar"], width=22, state="readonly")
        conn_filter.pack(anchor="w", pady=(0, 6))
        conn_filter.bind("<<ComboboxSelected>>", lambda _e: self._tb_render_connections())
        frame, tree = self._tb_tree(card, "conn", [
            ("proto", "Tür", 55, "w"), ("local", "Yerel adres", 190, "w"), ("remote", "Uzak adres", 190, "w"),
            ("state", "Durum", 85, "w"), ("process", "Uygulama", 225, "w"),
        ], 8)
        frame.pack(fill="x", pady=(0, 4))
        tk.Label(card, textvariable=self.tb_conn_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=700, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [("🔄 YENİLE", self.tb_refresh_connections, self.palette["ACCENT"])])

        # ---- 14) Dosya karma (hash) doğrulayıcı
        outer, card = self._glass_card(groups["disk"], "DOSYA KARMA (HASH) DOĞRULAYICI", "MD5 • SHA-1 • SHA-256")
        outer.pack(fill="x", pady=8)
        self._tb_entry(card, self.tb_hash_path_var).pack(fill="x", ipady=6, pady=(0, 6))
        tk.Label(card, text="Beklenen karma (isteğe bağlı — yapıştırırsan otomatik karşılaştırılır):", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8), anchor="w").pack(fill="x")
        self._tb_entry(card, self.tb_hash_expected_var).pack(fill="x", ipady=6, pady=(2, 6))
        self._tb_button_row(card, [
            ("📄 DOSYA SEÇ", self.tb_pick_hash_file, self.palette["ACCENT_2"]),
            ("🔐 HESAPLA", self.tb_start_hash, self.palette["ACCENT"]),
            ("⏹ DURDUR", lambda: self.tb_hash_cancel.set(), self.palette["RED"]),
        ])
        frame, tree = self._tb_tree(card, "hash", [("algo", "Tür", 80, "w"), ("hash", "Karma", 640, "w")], 3)
        frame.pack(fill="x", pady=(6, 4))
        tk.Label(card, textvariable=self.tb_hash_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=700, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [("📋 SEÇİLİ KARMAYI KOPYALA", self.tb_copy_selected_hash, self.palette["ACCENT"])])

        # ---- 15) Sistem dosyası denetleyici (SFC)
        outer, card = self._glass_card(groups["guvenlik"], "SİSTEM DOSYASI DENETLEYİCİ (SFC)", "WINDOWS'UN KENDİ ARACI")
        outer.pack(fill="x", pady=8)
        tk.Label(card, text="Bozuk veya değişmiş Windows sistem dosyalarını arar. \"Sadece denetle\" hiçbir şeyi değiştirmez; "
                            "\"Denetle ve onar\" bozuk dosyaları orijinaliyle değiştirir ve 10-30 dakika sürebilir.",
                 bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 9), wraplength=700, justify="left", anchor="w").pack(fill="x", pady=(0, 6))
        self.tb_sfc_progress = RoundedProgress(card, self.palette["SURFACE"], self.palette["ACCENT"])
        self.tb_sfc_progress.pack(fill="x", pady=(0, 6))
        tk.Label(card, textvariable=self.tb_sfc_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=700, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [
            ("🔍 SADECE DENETLE", lambda: self.tb_start_sfc("verify"), self.palette["ACCENT"]),
            ("🛠 DENETLE VE ONAR", lambda: self.tb_start_sfc("repair"), self.palette["ACCENT_2"]),
            ("⏹ DURDUR", lambda: self.tb_sfc_cancel.set(), self.palette["RED"]),
        ])

        # ---- 16) Hosts dosyası denetimi
        outer, card = self._glass_card(groups["guvenlik"], "HOSTS DOSYASI DENETİMİ", "YÖNLENDİRME VE ENGELLEMELERİ GÖSTERİR • YALNIZCA OKUR")
        outer.pack(fill="x", pady=8)
        frame, tree = self._tb_tree(card, "hosts", [
            ("ip", "IP", 120, "w"), ("host", "Alan adı", 230, "w"), ("kind", "Tür", 95, "w"), ("note", "Not", 300, "w"),
        ], 7)
        frame.pack(fill="x", pady=(0, 4))
        tree.bind("<<TreeviewSelect>>", lambda _e: self._tb_show_hosts_note())
        tk.Label(card, textvariable=self.tb_hosts_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=700, justify="left", anchor="w").pack(fill="x")
        self._tb_button_row(card, [
            ("🔄 YENİLE", self.tb_refresh_hosts, self.palette["ACCENT"]),
            ("📝 NOT DEFTERİNDE AÇ", self.tb_open_hosts_in_notepad, self.palette["ACCENT_2"]),
            ("📂 KLASÖRÜ AÇ", self.tb_open_hosts_folder, self.palette["ACCENT_2"]),
        ])

        # ---- v1.1.0: 10 yeni araç
        self._tb_card_folder_sizes(groups["disk"])
        self._tb_card_optimize(groups["disk"])
        self._tb_card_privacy(groups["bakim"])
        self._tb_card_troubleshoot(groups["bakim"])
        self._tb_card_programs(groups["perf"])
        self._tb_card_lan(groups["ag"])
        self._tb_card_ping(groups["ag"])
        self._tb_card_errors(groups["guvenlik"])
        self._tb_card_tasks(groups["guvenlik"])
        self._tb_card_updates(groups["guvenlik"])
        self._tb_select_tab(self.tb_active_tab)

        self.root.after(700, self.tb_start_health)
        self.root.after(3200, self.tb_prog_refresh)
        self.root.after(1300, self.tb_refresh_processes)
        self.root.after(1900, self.tb_refresh_hosts)
        self.root.after(2500, self.tb_refresh_connections)
        return page

    # ---------------------------------------------------------------- olay yönlendirici
    def _tb_on_event(self, name, payload):
        try:
            if name == "health":
                self.tb_health_busy = False
                self.tb_health_result = payload
                self._tb_render_health()
            elif name == "temp_scan":
                self.tb_temp_busy = False
                self.tb_temp_last_bytes = payload["total"]
                parts = " • ".join(f"{label}: {tbf.fmt_size(size)}" for label, size in payload["rows"])
                self.tb_temp_status_var.set(f"Temizlenebilir alan: {tbf.fmt_size(payload['total'])} ({payload['count']} dosya)  —  {parts}")
            elif name == "temp_clean":
                self.tb_temp_busy = False
                text = f"Temizlendi: {tbf.fmt_size(payload['freed'])} boşaldı • {payload['deleted']} dosya silindi • {payload['skipped']} dosya kullanımda/yeni olduğu için atlandı"
                if payload.get("recycle") is True:
                    text += " • geri dönüşüm kutusu boşaltıldı"
                self.tb_temp_status_var.set(text)
                self.status_var.set("Geçici dosya temizliği tamamlandı.")
                self._append_log(text)
                self.tb_start_health()
            elif name == "dns_flush":
                self.tb_dns_status_var.set(("✓ DNS önbelleği temizlendi." if payload["ok"] else "DNS önbelleği temizlenemedi: ") + ("" if payload["ok"] else str(payload["text"])))
                self._append_log(self.tb_dns_status_var.get())
            elif name == "dns_progress":
                self.tb_dns_status_var.set(f"DNS testi: {payload['done']}/{payload['total']} — {payload['name']}")
            elif name == "dns_done":
                self.tb_dns_busy = False
                tree = self.tb_trees.get("dns")
                if tree is not None and tree.winfo_exists():
                    tree.delete(*tree.get_children())
                    best = None
                    for row in payload["rows"]:
                        avg = f"{row['avg_ms']:.0f} ms" if row["avg_ms"] is not None else "yanıt yok"
                        low = f"{row['min_ms']:.0f} ms" if row["min_ms"] is not None else "—"
                        tag = ("good",) if best is None and row["avg_ms"] is not None else (() if row["avg_ms"] is not None else ("bad",))
                        if best is None and row["avg_ms"] is not None:
                            best = row
                        tree.insert("", "end", values=(row["name"], row["ip"], avg, low, f"{row['ok']}/{row['total']}", "★" if tag == ("good",) else ""), tags=tag)
                ping = payload.get("ping")
                ping_text = f" • İnternet gecikmesi: {ping:.0f} ms" if ping is not None else ""
                if payload["rows"] and payload["rows"][0]["avg_ms"] is not None:
                    top = payload["rows"][0]
                    self.tb_dns_status_var.set(f"En hızlı DNS: {top['name']} ({top['ip']}) ort. {top['avg_ms']:.0f} ms{ping_text}. Değiştirmek için 'AĞ AYARLARINI AÇ'.")
                else:
                    self.tb_dns_status_var.set("Hiçbir DNS sunucusundan yanıt alınamadı (güvenlik duvarı veya bağlantı sorunu olabilir)." + ping_text)
                self._append_log(self.tb_dns_status_var.get())
            elif name == "large_progress":
                self.tb_large_status_var.set(f"Taranıyor… {payload['scanned']} dosya bakıldı")
            elif name == "large_done":
                self.tb_large_busy = False
                tree = self.tb_trees.get("large")
                if tree is not None and tree.winfo_exists():
                    tree.delete(*tree.get_children())
                    for item in payload["files"]:
                        tree.insert("", "end", values=(tbf.fmt_size(item["size"]), item["path"]))
                extra = " (süre doldu, tarama yarıda kesildi)" if payload["timed_out"] else ""
                self.tb_large_status_var.set(f"{len(payload['files'])} büyük dosya bulundu • {payload['scanned']} dosya tarandı{extra}. Çift tıklayarak konumunu aç.")
                self._append_log(self.tb_large_status_var.get())
            elif name == "proc_list":
                self.tb_proc_busy = False
                tree = self.tb_trees.get("proc")
                if tree is not None and tree.winfo_exists():
                    tree.delete(*tree.get_children())
                    for row in payload["rows"]:
                        tag = ("dim",) if row["protected"] else (("warn",) if row["hint"] else ())
                        hint = "Korumalı sistem işlemi" if row["protected"] else row["hint"]
                        tree.insert("", "end", iid=str(row["pid"]), values=(row["name"], row["pid"], f"{row['mem_mb']:.0f} MB", hint), tags=tag)
                self.tb_proc_status_var.set(f"{len(payload['rows'])} işlem listelendi. Vurgulu satırlar oyun öncesi kapatılabilecek uygulamalardır.")
            elif name == "proc_ended":
                self.tb_proc_status_var.set(payload["text"])
                self._append_log(payload["text"])
                self.tb_refresh_processes()
            elif name == "wifi_progress":
                self.tb_wifi_status_var.set(f"Taranıyor… {payload['done']}/{payload['total']} — {payload['name']}")
            elif name == "wifi_done":
                self.tb_wifi_busy = False
                self.tb_wifi_results = payload["results"]
                self.tb_wifi_reveal = False
                self._tb_render_wifi()
                found = len(payload["results"])
                self.tb_wifi_status_var.set(
                    f"{found} kayıtlı ağ bulundu. Şifreler gizli — GÖSTER'e basarak açabilirsin." if found
                    else "Bu bilgisayarda kayıtlı bir Wi-Fi ağı bulunamadı."
                )
            elif name == "restore_point_done":
                self.tb_restore_busy = False
                self.tb_restore_status_var.set(payload["text"])
                self._append_log(payload["text"])
            elif name == "power_list":
                self.tb_power_busy = False
                tree = self.tb_trees.get("power")
                if tree is not None and tree.winfo_exists():
                    tree.delete(*tree.get_children())
                    for plan in payload["plans"]:
                        tag = ("good",) if plan["active"] else ()
                        tree.insert("", "end", iid=plan["guid"], values=(plan["name"], "● Aktif" if plan["active"] else ""), tags=tag)
                self.tb_power_status_var.set(f"{len(payload['plans'])} güç planı bulundu." if payload["plans"] else "Güç planı bulunamadı.")
            elif name == "power_set":
                self.tb_power_status_var.set(payload["text"])
                self._append_log(payload["text"])
                self.tb_refresh_power_plans()
            elif name == "speed_progress":
                labels = {"ping": "Gecikme ölçülüyor…", "download": "İndirme hızı ölçülüyor…", "upload": "Yükleme hızı ölçülüyor…"}
                self.tb_speed_status_var.set(labels.get(payload["stage"], "Test ediliyor…"))
            elif name == "speed_done":
                self.tb_speed_busy = False
                result = payload["result"]
                parts = []
                parts.append(f"Gecikme: {result['ping_ms']:.0f} ms" if result["ping_ms"] is not None else "Gecikme ölçülemedi")
                parts.append(f"İndirme: {result['download_mbps']:.1f} Mbps" if result["download_mbps"] is not None else "İndirme ölçülemedi")
                parts.append(f"Yükleme: {result['upload_mbps']:.1f} Mbps" if result["upload_mbps"] is not None else "Yükleme ölçülemedi")
                self.tb_speed_status_var.set(" • ".join(parts))
                self._append_log("Hız testi: " + " • ".join(parts))
            elif name == "battery_done":
                self.tb_battery_busy = False
                report = payload["report"]
                if not report.get("has_battery"):
                    self.tb_battery_status_var.set(report.get("error") or "Bu cihazda pil bulunamadı.")
                else:
                    bits = []
                    if report.get("health_pct") is not None:
                        bits.append(f"Pil sağlığı: %{report['health_pct']:.1f}")
                    if report.get("design_capacity_mwh") and report.get("full_charge_mwh"):
                        bits.append(f"Tasarım: {report['design_capacity_mwh']:,} mWh → Şu an: {report['full_charge_mwh']:,} mWh".replace(",", "."))
                    if report.get("cycle_count") is not None:
                        bits.append(f"Döngü sayısı: {report['cycle_count']}")
                    self.tb_battery_status_var.set(" • ".join(bits) if bits else "Pil raporu okunamadı.")
                self._append_log("Pil raporu: " + self.tb_battery_status_var.get())
            elif name == "dup_progress":
                if payload["phase"] == "scan":
                    self.tb_dup_status_var.set(f"Taranıyor… {payload['a']} dosya görüldü")
                else:
                    self.tb_dup_status_var.set(f"İçerikler karşılaştırılıyor… {payload['a']}/{payload['b']}")
            elif name == "dup_done":
                self.tb_dup_busy = False
                tree = self.tb_trees.get("dup")
                result = payload["result"]
                if tree is not None and tree.winfo_exists():
                    tree.delete(*tree.get_children())
                    shown = 0
                    for number, group in enumerate(result["groups"], 1):
                        for position, path in enumerate(group["paths"]):
                            if shown >= 800:
                                break
                            tree.insert("", "end", values=(f"#{number} · " + ("Asıl" if position == 0 else "Kopya"), tbf.fmt_size(group["size"]), path),
                                        tags=("good",) if position == 0 else ("warn",))
                            shown += 1
                tail = " (süre doldu, tarama yarıda kesildi)" if result["timed_out"] else (" (durduruldu)" if result["cancelled"] else "")
                if result["group_count"]:
                    self.tb_dup_status_var.set(f"{result['group_count']} yinelenen grup • kopyalarla boşa giden alan: {tbf.fmt_size(result['wasted_total'])} • {result['scanned']} dosya tarandı{tail}. Çift tıklayarak konumunu aç.")
                else:
                    self.tb_dup_status_var.set(f"Yinelenen dosya bulunamadı • {result['scanned']} dosya tarandı{tail}.")
                self._append_log("Yinelenen dosya taraması: " + self.tb_dup_status_var.get())
            elif name == "conn_list":
                self.tb_conn_busy = False
                self.tb_conn_rows = payload["rows"]
                self._tb_render_connections()
            elif name == "hash_progress":
                total = max(1, payload["total"])
                self.tb_hash_status_var.set(f"Hesaplanıyor… %{100 * payload['done'] // total}")
            elif name == "hash_done":
                self.tb_hash_busy = False
                results = payload["results"]
                tree = self.tb_trees.get("hash")
                if tree is not None and tree.winfo_exists():
                    tree.delete(*tree.get_children())
                if results is None:
                    self.tb_hash_status_var.set("Hesaplama durduruldu.")
                else:
                    if tree is not None and tree.winfo_exists():
                        for label, key in (("MD5", "md5"), ("SHA-1", "sha1"), ("SHA-256", "sha256")):
                            tree.insert("", "end", values=(label, results[key]))
                    text = f"Hesaplandı • {tbf.fmt_size(results['size'])}"
                    expected = self.tb_hash_expected_var.get().strip()
                    if expected:
                        algo, matched = tbf.compare_hash(expected, results)
                        if algo is None:
                            text += " • Yapıştırılan karma geçerli bir MD5/SHA-1/SHA-256 değeri değil."
                        elif matched:
                            text += f" • ✓ {algo.upper()} karması eşleşiyor — dosya beklenen dosyayla aynı."
                        else:
                            text += f" • ✗ {algo.upper()} karması EŞLEŞMİYOR — dosya değişmiş veya farklı olabilir."
                    self.tb_hash_status_var.set(text)
                    self._append_log("Dosya karması: " + text)
            elif name == "sfc_progress":
                if self.tb_sfc_progress is not None and self.tb_sfc_progress.winfo_exists():
                    self.tb_sfc_progress.value = payload["percent"]
                self.tb_sfc_status_var.set(f"Denetleniyor… %{payload['percent']} (pencereyi kapatma, bitene kadar bekle)")
            elif name == "sfc_done":
                self.tb_sfc_busy = False
                result = payload["result"]
                messages = {
                    "clean": "✓ Sistem dosyaların sağlam — bütünlük ihlali bulunamadı.",
                    "repaired": "✓ Bozuk dosyalar bulundu ve onarıldı. Değişikliklerin tamamlanması için bilgisayarı yeniden başlatman önerilir.",
                    "unfixable": "⚠ Bozuk dosyalar bulundu ancak bazıları onarılamadı. Ayrıntılar CBS.log dosyasında (C:\\Windows\\Logs\\CBS). Sonraki adım olarak DISM /Online /Cleanup-Image /RestoreHealth komutu denenebilir.",
                    "violations": "⚠ Bütünlük ihlalleri bulundu. \"Denetle ve onar\" ile onarabilirsin.",
                    "pending": "⚠ Bekleyen bir sistem onarımı var. Önce bilgisayarı yeniden başlat, sonra tekrar dene.",
                    "cancelled": "Denetim durduruldu.",
                }
                if result["result"] == "error":
                    text = result["text"]
                elif result["result"] in messages:
                    text = messages[result["result"]]
                else:
                    text = "Denetim tamamlandı. " + (result["text"] or "Ayrıntılar için CBS.log dosyasına bakabilirsin.")
                if self.tb_sfc_progress is not None and self.tb_sfc_progress.winfo_exists():
                    self.tb_sfc_progress.value = 100 if result["result"] not in ("error", "cancelled") else self.tb_sfc_progress.value
                self.tb_sfc_status_var.set(text)
                self._append_log("SFC: " + text)
            elif name == "hosts_done":
                self.tb_hosts_busy = False
                report = payload["report"]
                self.tb_hosts_path = report["path"]
                tree = self.tb_trees.get("hosts")
                if tree is not None and tree.winfo_exists():
                    tree.delete(*tree.get_children())
                    tags = {"bad": ("bad",), "warn": ("warn",), "info": ("dim",), "ok": ("good",)}
                    for entry in report["entries"]:
                        tree.insert("", "end", values=(entry["ip"], entry["host"], entry["kind"], entry["note"]), tags=tags.get(entry["level"], ()))
                if report.get("error"):
                    self.tb_hosts_status_var.set(report["error"])
                else:
                    counts = report["counts"]
                    summary = f"{report.get('total', 0)} kayıt • son değişiklik {report['modified']} • {tbf.fmt_size(report['size'])}"
                    if counts.get("bad"):
                        summary += f" • ⚠ {counts['bad']} şüpheli satır (kırmızı)"
                    elif counts.get("warn"):
                        summary += f" • {counts['warn']} dikkat edilecek satır (vurgulu)"
                    else:
                        summary += " • şüpheli bir yönlendirme yok ✓"
                    if report.get("truncated"):
                        summary += " • liste kısaltıldı"
                    self.tb_hosts_status_var.set(summary)
            elif name == "ui":
                fn, args = payload
                fn(*args)
            elif name == "call_done":
                key, done, result = payload
                self.tb_busy.discard(key)
                try:
                    done(result)
                except Exception as exc:
                    core.log_line(traceback.format_exc())
                    self.status_var.set("Araç Kutusu hatası: " + str(exc))
            elif name == "call_error":
                key, exc = payload
                self.tb_busy.discard(key)
                self.status_var.set("Araç Kutusu hatası: " + str(exc))
                self._append_log("ARAÇ KUTUSU HATASI: " + str(exc))
            elif name == "error":
                for flag in ("tb_health_busy", "tb_temp_busy", "tb_dns_busy", "tb_large_busy", "tb_proc_busy", "tb_wifi_busy",
                             "tb_restore_busy", "tb_power_busy", "tb_speed_busy", "tb_battery_busy",
                             "tb_dup_busy", "tb_conn_busy", "tb_hash_busy", "tb_sfc_busy", "tb_hosts_busy"):
                    setattr(self, flag, False)
                self.status_var.set("Araç Kutusu hatası: " + str(payload))
                self._append_log("ARAÇ KUTUSU HATASI: " + str(payload))
        except tk.TclError:
            pass

    # ---------------------------------------------------------------- 1) sağlık puanı
    def _tb_health_color(self, score):
        return "GREEN" if score >= 75 else ("GOLD" if score >= 55 else "RED")

    def _tb_draw_ring(self, score):
        canvas = self.tb_ring_canvas
        if canvas is None or not canvas.winfo_exists():
            return
        canvas.delete("all")
        color_key = self._tb_health_color(score)
        size = int(canvas.cget("width"))
        data = _render_score_ring(score, size, _tk_rgb(canvas, self.palette[color_key]),
                                  _tk_rgb(canvas, self.palette["BORDER"]), _tk_rgb(canvas, canvas.cget("bg")))
        self._tb_ring_photo = tk.PhotoImage(master=canvas, data=data, format="PPM")
        canvas.create_image(0, 0, anchor="nw", image=self._tb_ring_photo)
        canvas.create_text(size / 2, size * 70 / 150, text=str(score), fill=self.palette["TEXT"], font=("Segoe UI Black", 30, "bold"))
        canvas.create_text(size / 2, size * 103 / 150, text="/ 100", fill=self.palette["MUTED"], font=("Segoe UI", 9))

    def _tb_render_health(self):
        result = self.tb_health_result
        body = self.tb_health_items_body
        if body is None or not body.winfo_exists():
            return
        for child in body.winfo_children():
            child.destroy()
        if not result:
            self._tb_draw_ring(0)
            return
        self._tb_draw_ring(result["score"])
        self.tb_health_status_var.set(f"{result['grade']} — {result['score']}/100")
        colors = {"ok": self.palette["GREEN"], "warning": self.palette["GOLD"], "bad": self.palette["RED"]}
        for item in result["items"]:
            row = tk.Frame(body, bg=self.palette["PANEL"])
            row.pack(fill="x", pady=1)
            tk.Label(row, text="●", bg=self.palette["PANEL"], fg=colors[item["level"]], font=("Segoe UI", 9)).pack(side="left")
            text = f"{item['title']}: {item['detail']}"
            if item["tip"]:
                text += f"  —  {item['tip']}"
            tk.Label(row, text=text, bg=self.palette["PANEL"], fg=self.palette["TEXT"] if item["level"] == "ok" else colors[item["level"]],
                     font=("Segoe UI", 9), anchor="w", justify="left", wraplength=620).pack(side="left", padx=(6, 0))

    def tb_start_health(self):
        if self.tb_health_busy:
            return
        self.tb_health_busy = True
        self.tb_health_status_var.set("Puan hesaplanıyor…")
        threading.Thread(target=self._tb_health_worker, daemon=True).start()

    def _tb_health_worker(self):
        try:
            temp_bytes = self.tb_temp_last_bytes
            if temp_bytes is None:
                paths = [p for target in tbf.temp_targets() for p in target["paths"]]
                temp_bytes, _count = tbf.scan_paths(paths, 1.0)
            self.events.put(("tb_feature", "health", tbf.compute_health(tbf.collect_health_inputs(temp_bytes))))
        except Exception as exc:
            core.log_line(traceback.format_exc())
            self.events.put(("tb_feature", "error", exc))

    # ---------------------------------------------------------------- 2) geçici dosyalar
    def _tb_selected_temp_targets(self):
        return [t for t in tbf.temp_targets() if self.tb_temp_vars[t["key"]].get()]

    def tb_scan_temp(self):
        if self.tb_temp_busy:
            return
        targets = self._tb_selected_temp_targets()
        if not targets:
            self.tb_temp_status_var.set("Önce en az bir temizlik hedefi aç.")
            return
        self.tb_temp_busy = True
        self.tb_temp_status_var.set("Taranıyor…")

        def worker():
            try:
                rows, total, count = [], 0, 0
                for target in targets:
                    size, files = tbf.scan_paths(target["paths"], 1.0)
                    rows.append((target["label"], size))
                    total += size
                    count += files
                self.events.put(("tb_feature", "temp_scan", {"rows": rows, "total": total, "count": count}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    def tb_clean_temp(self):
        if self.tb_temp_busy:
            return
        targets = self._tb_selected_temp_targets()
        recycle = self.tb_recycle_var.get()
        if not targets and not recycle:
            self.tb_temp_status_var.set("Önce en az bir temizlik hedefi aç.")
            return
        message = "Seçili klasörlerdeki 1 günden eski geçici dosyalar silinecek."
        if recycle:
            message += "\n\nGeri dönüşüm kutusu da kalıcı olarak boşaltılacak."
        if not messagebox.askyesno(APP_NAME, message + "\n\nDevam edilsin mi?", parent=self.root):
            return
        self.tb_temp_busy = True
        self.tb_temp_status_var.set("Temizleniyor…")

        def worker():
            try:
                freed = deleted = skipped = 0
                for target in targets:
                    result = tbf.clean_paths(target["paths"], 1.0)
                    freed += result["freed"]
                    deleted += result["deleted"]
                    skipped += result["skipped"]
                recycled = tbf.empty_recycle_bin() if recycle else None
                self.tb_temp_last_bytes = None
                self.events.put(("tb_feature", "temp_clean", {"freed": freed, "deleted": deleted, "skipped": skipped, "recycle": recycled}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------------- 3) DNS & ağ
    def tb_flush_dns(self):
        def worker():
            ok, text = tbf.flush_dns()
            self.events.put(("tb_feature", "dns_flush", {"ok": ok, "text": text}))
        self.tb_dns_status_var.set("DNS önbelleği temizleniyor…")
        threading.Thread(target=worker, daemon=True).start()

    def tb_start_dns_test(self):
        if self.tb_dns_busy:
            return
        self.tb_dns_busy = True
        self.tb_dns_status_var.set("DNS sunucuları test ediliyor…")

        def worker():
            try:
                def progress(done, total, name):
                    self.events.put(("tb_feature", "dns_progress", {"done": done, "total": total, "name": name}))
                rows = tbf.dns_benchmark(progress=progress)
                ping_values = tbf.tcp_latency("1.1.1.1", 443, 3, 2.0)
                ping = (sum(ping_values) / len(ping_values)) if ping_values else None
                self.events.put(("tb_feature", "dns_done", {"rows": rows, "ping": ping}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    def tb_open_network_settings(self):
        try:
            if hasattr(os, "startfile"):
                os.startfile("ms-settings:network")
            self.status_var.set("Windows ağ ayarları açıldı.")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Ağ ayarları açılamadı:\n{exc}", parent=self.root)

    # ---------------------------------------------------------------- 4) büyük dosyalar
    def tb_pick_large_folder(self):
        chosen = filedialog.askdirectory(parent=self.root, initialdir=self.tb_large_path_var.get() or str(Path.home()))
        if chosen:
            self.tb_large_path_var.set(chosen)

    def tb_start_large_scan(self):
        if self.tb_large_busy:
            return
        root_path = self.tb_large_path_var.get().strip()
        if not root_path or not Path(root_path).is_dir():
            self.tb_large_status_var.set("Geçerli bir klasör seç.")
            return
        text = self.tb_large_min_var.get().split()
        min_bytes = int(float(text[0]) * (1024 ** 3 if text[1] == "GB" else 1024 ** 2))
        self.tb_large_busy = True
        self.tb_large_cancel.clear()
        self.tb_large_status_var.set("Taranıyor…")

        def worker():
            try:
                result = tbf.find_large_files(
                    root_path, 30, min_bytes, cancel=self.tb_large_cancel.is_set,
                    progress=lambda scanned, _cur: self.events.put(("tb_feature", "large_progress", {"scanned": scanned})),
                )
                self.events.put(("tb_feature", "large_done", result))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    def tb_stop_large_scan(self):
        self.tb_large_cancel.set()
        self.tb_large_status_var.set("Tarama durduruluyor…")

    def tb_open_selected_large(self):
        tree = self.tb_trees.get("large")
        if tree is None or not tree.selection():
            self.tb_large_status_var.set("Önce listeden bir dosya seç.")
            return
        path = tree.item(tree.selection()[0], "values")[1]
        try:
            if os.name == "nt":
                subprocess.Popen(f'explorer.exe /select,"{path}"')
            else:
                subprocess.Popen(["xdg-open", str(Path(path).parent)])
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Konum açılamadı:\n{exc}", parent=self.root)

    # ---------------------------------------------------------------- 5) uygulama avcısı
    def tb_refresh_processes(self):
        if self.tb_proc_busy:
            return
        self.tb_proc_busy = True
        self.tb_proc_status_var.set("İşlemler okunuyor…")

        def worker():
            try:
                self.events.put(("tb_feature", "proc_list", {"rows": tbf.list_processes(40)}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    def tb_end_selected_process(self):
        tree = self.tb_trees.get("proc")
        if tree is None or not tree.selection():
            self.tb_proc_status_var.set("Önce listeden bir uygulama seç.")
            return
        name, pid = tree.item(tree.selection()[0], "values")[0:2]
        if tbf.is_protected_process(str(name), int(pid)):
            self.tb_proc_status_var.set(f"{name} korumalı bir sistem işlemi; kapatılamaz.")
            return
        if not messagebox.askyesno(APP_NAME, f"{name} (PID {pid}) kapatılsın mı?\n\nKaydedilmemiş veriler kaybolabilir.", parent=self.root):
            return

        def worker():
            ok, text = tbf.end_process(int(pid), str(name))
            self.events.put(("tb_feature", "proc_ended", {"text": (f"✓ {name} kapatıldı." if ok else f"{name} kapatılamadı: {text}")}))
        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------------- 7) kayıtlı Wi-Fi şifreleri
    def tb_start_wifi_scan(self):
        if self.tb_wifi_busy:
            return
        self.tb_wifi_busy = True
        self.tb_wifi_status_var.set("Kayıtlı Wi-Fi ağları taranıyor…")

        def worker():
            try:
                def progress(done, total, name):
                    self.events.put(("tb_feature", "wifi_progress", {"done": done, "total": total, "name": name}))
                results = tbf.list_wifi_with_passwords(progress=progress)
                self.events.put(("tb_feature", "wifi_done", {"results": results}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    def _tb_render_wifi(self):
        tree = self.tb_trees.get("wifi")
        if tree is None or not tree.winfo_exists():
            return
        tree.delete(*tree.get_children())
        for item in self.tb_wifi_results:
            if item["password"]:
                shown = item["password"] if self.tb_wifi_reveal else "•" * min(12, max(6, len(item["password"])))
                tag = ("good",)
            else:
                shown = "—"
                tag = ("dim",)
            tree.insert("", "end", values=(item["ssid"], shown, item["note"]), tags=tag)

    def tb_toggle_wifi_reveal(self):
        if not self.tb_wifi_results:
            self.tb_wifi_status_var.set("Önce AĞLARI TARA'ya basarak kayıtlı ağları listele.")
            return
        self.tb_wifi_reveal = not self.tb_wifi_reveal
        self._tb_render_wifi()
        self.tb_wifi_status_var.set("Şifreler gösteriliyor." if self.tb_wifi_reveal else "Şifreler gizlendi.")

    # ---------------------------------------------------------------- 8) geri yükleme noktası
    def tb_create_restore_point(self):
        if self.tb_restore_busy:
            return
        description = self.tb_restore_desc_var.get().strip() or "T-Booster Yedek Noktası"
        if not messagebox.askyesno(APP_NAME, f'"{description}" adıyla bir Windows geri yükleme noktası oluşturulsun mu?\n\nBu birkaç dakika sürebilir.', parent=self.root):
            return
        self.tb_restore_busy = True
        self.tb_restore_status_var.set("Geri yükleme noktası oluşturuluyor, bu biraz zaman alabilir…")

        def worker():
            try:
                ok, text = tbf.create_restore_point(description)
                self.events.put(("tb_feature", "restore_point_done", {"text": ("✓ " + text) if ok else text}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------------- 9) güç planı yöneticisi
    def tb_refresh_power_plans(self):
        if self.tb_power_busy:
            return
        self.tb_power_busy = True
        self.tb_power_status_var.set("Güç planları okunuyor…")

        def worker():
            try:
                self.events.put(("tb_feature", "power_list", {"plans": tbf.list_power_plans()}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    def tb_activate_power_plan(self):
        tree = self.tb_trees.get("power")
        if tree is None or not tree.selection():
            self.tb_power_status_var.set("Önce listeden bir güç planı seç.")
            return
        guid = tree.selection()[0]
        name = tree.item(guid, "values")[0]

        def worker():
            ok, text = tbf.set_active_power_plan(guid)
            self.events.put(("tb_feature", "power_set", {"text": (f"✓ {name} aktif edildi." if ok else f"{name} aktif edilemedi: {text}")}))
        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------------- 10) internet hız testi
    def tb_start_speed_test(self):
        if self.tb_speed_busy:
            return
        self.tb_speed_busy = True
        self.tb_speed_status_var.set("Test başlıyor…")

        def worker():
            try:
                def progress(stage):
                    self.events.put(("tb_feature", "speed_progress", {"stage": stage}))
                result = tbf.run_speed_test(progress=progress)
                self.events.put(("tb_feature", "speed_done", {"result": result}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------------- 11) pil sağlığı raporu
    def tb_start_battery_report(self):
        if self.tb_battery_busy:
            return
        self.tb_battery_busy = True
        self.tb_battery_status_var.set("Pil raporu hazırlanıyor…")

        def worker():
            try:
                self.events.put(("tb_feature", "battery_done", {"report": tbf.battery_health_report()}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------------- ortak yardımcılar (12-16)
    def _tb_entry(self, parent, variable):
        return tk.Entry(parent, textvariable=variable, bg=self.palette["PANEL_2"], fg=self.palette["TEXT"],
                        insertbackground=self.palette["ACCENT"], relief="flat", highlightthickness=1,
                        highlightbackground=self.palette["BORDER"], highlightcolor=self.palette["ACCENT"], font=("Segoe UI", 10))

    def _tb_pick_folder(self, variable):
        chosen = filedialog.askdirectory(parent=self.root, initialdir=variable.get() or str(Path.home()))
        if chosen:
            variable.set(chosen)

    def _tb_reveal_path(self, path):
        try:
            if os.name == "nt":
                subprocess.Popen(["explorer.exe", "/select,", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(Path(path).parent)])
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Konum açılamadı:\n{exc}", parent=self.root)

    @staticmethod
    def _tb_parse_size(text):
        number, unit = text.split()
        return int(float(number) * (1024 ** 3 if unit == "GB" else 1024 ** 2))

    # ---------------------------------------------------------------- 12) yinelenen dosyalar
    def tb_start_dup_scan(self):
        if self.tb_dup_busy:
            return
        root_path = self.tb_dup_path_var.get().strip()
        if not root_path or not Path(root_path).is_dir():
            self.tb_dup_status_var.set("Geçerli bir klasör seç.")
            return
        min_bytes = self._tb_parse_size(self.tb_dup_min_var.get())
        self.tb_dup_busy = True
        self.tb_dup_cancel.clear()
        self.tb_dup_status_var.set("Taranıyor…")

        def worker():
            try:
                def progress(phase, a, b=0):
                    self.events.put(("tb_feature", "dup_progress", {"phase": phase, "a": a, "b": b}))
                result = tbf.find_duplicate_files(root_path, min_bytes, cancel=self.tb_dup_cancel.is_set, progress=progress)
                self.events.put(("tb_feature", "dup_done", {"result": result}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    def tb_stop_dup_scan(self):
        self.tb_dup_cancel.set()
        self.tb_dup_status_var.set("Tarama durduruluyor…")

    def tb_open_selected_dup(self):
        tree = self.tb_trees.get("dup")
        if tree is None or not tree.selection():
            self.tb_dup_status_var.set("Önce listeden bir dosya seç.")
            return
        self._tb_reveal_path(tree.item(tree.selection()[0], "values")[2])

    # ---------------------------------------------------------------- 13) açık ağ bağlantıları
    def tb_refresh_connections(self):
        if self.tb_conn_busy:
            return
        self.tb_conn_busy = True
        self.tb_conn_status_var.set("Bağlantılar okunuyor…")

        def worker():
            try:
                self.events.put(("tb_feature", "conn_list", {"rows": tbf.list_connections()}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    def _tb_render_connections(self):
        tree = self.tb_trees.get("conn")
        if tree is None or not tree.winfo_exists():
            return
        mode = self.tb_conn_filter_var.get()
        rows = self.tb_conn_rows
        if mode == "Dinleyen portlar":
            visible = [r for r in rows if r["listening"]]
        elif mode == "Kurulu bağlantılar":
            visible = [r for r in rows if r["established"]]
        else:
            visible = rows
        tree.delete(*tree.get_children())
        for row in visible[:600]:
            tag = ("warn",) if row["exposed"] else (("good",) if row["established"] else ())
            tree.insert("", "end", values=(row["proto"], row["local"], row["remote"], row["state"], f"{row['process']} ({row['pid']})"), tags=tag)
        if not rows:
            self.tb_conn_status_var.set("Bağlantı bilgisi okunamadı (yalnızca Windows'ta çalışır).")
            return
        listening = sum(1 for r in rows if r["listening"])
        exposed = sum(1 for r in rows if r["exposed"])
        established = sum(1 for r in rows if r["established"])
        self.tb_conn_status_var.set(
            f"{len(rows)} kayıt • {listening} dinleyen port ({exposed} tanesi tüm ağ arayüzlerine açık — vurgulu satırlar) • {established} kurulu bağlantı"
            + (" • ilk 600 satır gösteriliyor" if len(visible) > 600 else ""))

    # ---------------------------------------------------------------- 14) dosya karma
    def tb_pick_hash_file(self):
        chosen = filedialog.askopenfilename(parent=self.root, initialdir=str(Path.home()))
        if chosen:
            self.tb_hash_path_var.set(chosen)

    def tb_start_hash(self):
        if self.tb_hash_busy:
            return
        path = self.tb_hash_path_var.get().strip().strip('"')
        if not path or not Path(path).is_file():
            self.tb_hash_status_var.set("Geçerli bir dosya seç.")
            return
        self.tb_hash_busy = True
        self.tb_hash_cancel.clear()
        self.tb_hash_status_var.set("Hesaplanıyor…")

        def worker():
            try:
                def progress(done, total):
                    self.events.put(("tb_feature", "hash_progress", {"done": done, "total": total}))
                results = tbf.hash_file(path, cancel=self.tb_hash_cancel.is_set, progress=progress)
                self.events.put(("tb_feature", "hash_done", {"results": results}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    def tb_copy_selected_hash(self):
        tree = self.tb_trees.get("hash")
        if tree is None or not tree.selection():
            self.tb_hash_status_var.set("Önce listeden kopyalanacak karmayı seç.")
            return
        label, value = tree.item(tree.selection()[0], "values")
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.tb_hash_status_var.set(f"{label} karması panoya kopyalandı.")

    # ---------------------------------------------------------------- 15) SFC
    def tb_start_sfc(self, mode):
        if self.tb_sfc_busy:
            return
        if mode == "repair" and not messagebox.askyesno(
                APP_NAME,
                "Sistem dosyası onarımı bozuk Windows dosyalarını değiştirebilir ve 10-30 dakika sürebilir.\n\n"
                "Önce 8. karttan bir geri yükleme noktası oluşturman önerilir.\n\nDevam edilsin mi?",
                parent=self.root):
            return
        self.tb_sfc_busy = True
        self.tb_sfc_cancel.clear()
        if self.tb_sfc_progress is not None:
            self.tb_sfc_progress.value = 0
        self.tb_sfc_status_var.set("Denetim başlatılıyor…")

        def worker():
            try:
                result = tbf.run_sfc(mode, progress=lambda pct: self.events.put(("tb_feature", "sfc_progress", {"percent": pct})),
                                     cancel=self.tb_sfc_cancel.is_set)
                self.events.put(("tb_feature", "sfc_done", {"result": result}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------------- 16) hosts dosyası
    def tb_refresh_hosts(self):
        if self.tb_hosts_busy:
            return
        self.tb_hosts_busy = True

        def worker():
            try:
                self.events.put(("tb_feature", "hosts_done", {"report": tbf.read_hosts_file()}))
            except Exception as exc:
                self.events.put(("tb_feature", "error", exc))
        threading.Thread(target=worker, daemon=True).start()

    def _tb_show_hosts_note(self):
        tree = self.tb_trees.get("hosts")
        if tree is None or not tree.selection():
            return
        ip, host, kind, note = tree.item(tree.selection()[0], "values")
        self.tb_hosts_status_var.set(f"{host or ip} — {kind}: {note}")

    def tb_open_hosts_in_notepad(self):
        path = self.tb_hosts_path or tbf.hosts_path()
        try:
            if os.name != "nt":
                raise OSError("Not Defteri yalnızca Windows'ta açılabilir.")
            subprocess.Popen(["notepad.exe", path])
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Hosts dosyası açılamadı:\n{exc}", parent=self.root)

    def tb_open_hosts_folder(self):
        self._tb_reveal_path(self.tb_hosts_path or tbf.hosts_path())

    # ====================================================================
    # v1.1.0 — Araç Kutusu: ortak yardımcılar, kategori sekmeleri, 10 yeni kart
    # ====================================================================
    def _tb_ui(self, fn, *args):
        """Arka plan iş parçacığından arayüz iş parçacığında fn(*args) çağırır."""
        self.events.put(("tb_feature", "ui", (fn, args)))

    def _tb_run(self, key, work, done, status_var=None, start_text=None):
        """work() arka planda çalışır; bitince done(sonuç) arayüz iş parçacığında çağrılır."""
        if key in self.tb_busy:
            return False
        self.tb_busy.add(key)
        if status_var is not None and start_text:
            status_var.set(start_text)

        def worker():
            try:
                result = work()
            except Exception as exc:
                core.log_line(traceback.format_exc())
                self.events.put(("tb_feature", "call_error", (key, exc)))
                return
            self.events.put(("tb_feature", "call_done", (key, done, result)))
        threading.Thread(target=worker, daemon=True).start()
        return True

    def _tb_new_card(self, parent, title, subtitle):
        outer, card = self._glass_card(parent, title, subtitle)
        outer.pack(fill="x", pady=8)
        return card

    def _tb_note(self, parent, text):
        tk.Label(parent, text=text, bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 9),
                 wraplength=700, justify="left", anchor="w").pack(fill="x", pady=(0, 6))

    def _tb_status(self, parent, variable, pady=(2, 0)):
        label = tk.Label(parent, textvariable=variable, bg=self.palette["PANEL"], fg=self.palette["GOLD"],
                         font=("Segoe UI Semibold", 9), wraplength=700, justify="left", anchor="w")
        label.pack(fill="x", pady=pady)
        return label

    def _tb_open_uri(self, uri):
        try:
            if os.name != "nt":
                raise OSError("Bu bağlantı yalnızca Windows'ta açılır.")
            os.startfile(uri)
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Açılamadı:\n{exc}", parent=self.root)

    # ---------------------------------------------------------------- sekmeler
    def _tb_make_groups(self, body):
        self.tb_tabbar = tk.Canvas(body, height=46, bg=self.palette["PANEL"], highlightthickness=0, bd=0, cursor="hand2")
        self.tb_tabbar.pack(fill="x", pady=(2, 8))
        self.tb_tabbar.bind("<Configure>", lambda _e: self._tb_draw_tabs())
        self.tb_tabbar.bind("<Button-1>", self._tb_tab_click)
        self.tb_groups = {key: tk.Frame(body, bg=self.palette["PANEL"]) for key, _label in self.tb_tabs}
        return self.tb_groups

    def _tb_draw_tabs(self):
        canvas = self.tb_tabbar
        if canvas is None or not canvas.winfo_exists():
            return
        canvas.delete("all")
        width = max(320, canvas.winfo_width())
        height, gap = 42, 6
        count = len(self.tb_tabs)
        segment = (width - gap * (count - 1)) / count
        self.tb_tab_hit = []
        for index, (key, label) in enumerate(self.tb_tabs):
            x1 = index * (segment + gap)
            x2 = x1 + segment
            active = key == self.tb_active_tab
            cards = len(self.tb_groups[key].winfo_children()) if key in self.tb_groups else 0
            self._round_rect(canvas, x1, 2, x2, height, 12,
                             fill=BUTTON_HOVER if active else BUTTON_ACTIVE,
                             outline="#a9d0ff" if active else BUTTON_HOVER, width=1)
            canvas.create_text((x1 + x2) / 2, (2 + height) / 2, text=f"{label}  ·  {cards}",
                               fill=BUTTON_TEXT, font=("Segoe UI Semibold", 9, "bold"))
            self.tb_tab_hit.append((x1, x2, key))

    def _tb_tab_click(self, event):
        for x1, x2, key in self.tb_tab_hit:
            if x1 <= event.x <= x2:
                self._tb_select_tab(key)
                return

    def _tb_select_tab(self, key):
        if key not in self.tb_groups:
            key = self.tb_tabs[0][0]
        self.tb_active_tab = key
        for frame in self.tb_groups.values():
            frame.pack_forget()
        self.tb_groups[key].pack(fill="x")
        self._tb_draw_tabs()
        def scroll_top():
            # Tuval, bu çağrı beklerken (örn. tema değişiminde) yeniden kurulmuş olabilir; her seferinde güncelini al.
            canvas = self.scroll_canvases.get("toolbox")
            try:
                if canvas is not None and canvas.winfo_exists():
                    canvas.yview_moveto(0.0)
            except tk.TclError:
                pass
        self.root.after_idle(scroll_top)

    # ---------------------------------------------------------------- 17) klasör boyutu analizi
    def _tb_card_folder_sizes(self, parent):
        card = self._tb_new_card(parent, "KLASÖR BOYUTU ANALİZİ", "HANGİ KLASÖR NE KADAR YER KAPLIYOR • YALNIZCA OKUR")
        self._tb_entry(card, self.tb_fs_path_var).pack(fill="x", ipady=6, pady=(0, 4))
        self._tb_button_row(card, [
            ("📁 KLASÖR SEÇ", lambda: self._tb_pick_folder(self.tb_fs_path_var), self.palette["ACCENT_2"]),
            ("📊 ANALİZ ET", self.tb_fs_start, self.palette["ACCENT"]),
            ("⏹ DURDUR", lambda: self.tb_fs_cancel.set(), self.palette["RED"]),
        ])
        frame, tree = self._tb_tree(card, "fs", [("name", "Klasör", 260, "w"), ("size", "Boyut", 90, "e"),
                                                 ("share", "Pay", 230, "w"), ("files", "Dosya", 80, "e")], 8)
        frame.pack(fill="x", pady=(6, 4))
        tree.bind("<Double-1>", lambda _e: self.tb_fs_dive())
        self._tb_status(card, self.tb_fs_status_var)
        self._tb_button_row(card, [("⬇ SEÇİLİ KLASÖRE İN", self.tb_fs_dive, self.palette["ACCENT"]),
                                   ("📂 KONUMU AÇ", self.tb_fs_reveal, self.palette["ACCENT_2"])])

    def tb_fs_start(self):
        path = self.tb_fs_path_var.get().strip().strip('"')
        if not path or not Path(path).is_dir():
            self.tb_fs_status_var.set("Geçerli bir klasör seç.")
            return
        self.tb_fs_cancel.clear()
        self._tb_run("fs", lambda: tbf.folder_sizes(path, cancel=self.tb_fs_cancel.is_set,
                                                    progress=lambda n, name: self._tb_ui(self.tb_fs_status_var.set, f"Taranıyor… {n}. klasör: {name}")),
                     self._tb_fs_done, self.tb_fs_status_var, "Taranıyor…")

    def _tb_fs_done(self, result):
        tree = self.tb_trees.get("fs")
        if result["error"]:
            self.tb_fs_status_var.set(result["error"])
            return
        total = max(1, result["total"])
        if tree is not None and tree.winfo_exists():
            tree.delete(*tree.get_children())
            for index, item in enumerate(result["items"][:200]):
                share = 100 * item["size"] / total
                tree.insert("", "end", iid=str(index), values=(item["name"], tbf.fmt_size(item["size"]),
                                                               f"{share:4.1f}%  " + "█" * round(share / 5), item["files"]),
                            tags=("warn",) if share >= 25 else ())
        self.tb_fs_rows = result["items"]
        tail = " (süre doldu, kısmi sonuç)" if result["timed_out"] else (" (durduruldu)" if result["cancelled"] else "")
        self.tb_fs_status_var.set(f"Toplam {tbf.fmt_size(result['total'])} • {len(result['items'])} öğe{tail}. Bir klasöre çift tıklayarak içine inebilirsin.")

    def _tb_fs_selected(self):
        tree = self.tb_trees.get("fs")
        if tree is None or not tree.selection():
            self.tb_fs_status_var.set("Önce listeden bir klasör seç.")
            return None
        return self.tb_fs_rows[int(tree.selection()[0])]

    def tb_fs_dive(self):
        item = self._tb_fs_selected()
        if item and not item.get("loose"):
            self.tb_fs_path_var.set(item["path"])
            self.tb_fs_start()

    def tb_fs_reveal(self):
        item = self._tb_fs_selected()
        if item:
            self._tb_reveal_path(item["path"])

    # ---------------------------------------------------------------- 18) gizlilik temizleyici
    def _tb_card_privacy(self, parent):
        card = self._tb_new_card(parent, "GİZLİLİK TEMİZLEYİCİ", "İZ BIRAKAN GEÇMİŞLERİ SİLER")
        for target in tbf.privacy_targets():
            self._tb_toggle_row(card, target["label"], target["note"], self.tb_priv_vars[target["key"]], self.palette["GREEN"])
        self._tb_status(card, self.tb_priv_status_var, pady=(8, 0))
        self._tb_button_row(card, [("🔎 TARA", self.tb_priv_scan, self.palette["ACCENT"]),
                                   ("🧹 SEÇİLİLERİ TEMİZLE", self.tb_priv_clean, self.palette["GREEN"])])

    def _tb_priv_selected(self):
        return [t for t in tbf.privacy_targets() if self.tb_priv_vars[t["key"]].get()]

    def tb_priv_scan(self):
        targets = self._tb_priv_selected()
        if not targets:
            self.tb_priv_status_var.set("Önce en az bir öğeyi aç.")
            return

        def done(counts):
            labels = {t["key"]: t["label"] for t in targets}
            parts = [f"{labels[k]}: {'—' if v is None else v}" for k, v in counts.items()]
            self.tb_priv_status_var.set("Bulunan kayıtlar → " + " • ".join(parts))
        self._tb_run("priv", lambda: tbf.scan_privacy(targets), done, self.tb_priv_status_var, "Taranıyor…")

    def tb_priv_clean(self):
        targets = self._tb_priv_selected()
        if not targets:
            self.tb_priv_status_var.set("Önce en az bir öğeyi aç.")
            return
        if not messagebox.askyesno(APP_NAME, "Seçili geçmişler kalıcı olarak silinecek (dosyalar silinmez, yalnızca geçmiş kayıtları).\n\nDevam edilsin mi?", parent=self.root):
            return

        def done(results):
            removed = sum(r["removed"] for r in results)
            failed = [r["label"] for r in results if r["error"]]
            text = f"Temizlendi: {removed} kayıt silindi."
            if failed:
                text += " Sorun çıkanlar: " + ", ".join(failed)
            self.tb_priv_status_var.set(text)
            self._append_log("Gizlilik temizliği: " + text)
        self._tb_run("priv", lambda: tbf.clean_privacy(targets), done, self.tb_priv_status_var, "Temizleniyor…")

    # ---------------------------------------------------------------- 19) yüklü programlar
    def _tb_card_programs(self, parent):
        card = self._tb_new_card(parent, "YÜKLÜ PROGRAMLAR", "BOYUTA GÖRE SIRALI • KALDIRICIYI AÇAR")
        tk.Label(card, text="Ada veya yayıncıya göre ara:", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8), anchor="w").pack(fill="x")
        self._tb_entry(card, self.tb_prog_filter_var).pack(fill="x", ipady=6, pady=(2, 6))
        frame, tree = self._tb_tree(card, "prog", [("name", "Program", 250, "w"), ("version", "Sürüm", 90, "w"),
                                                   ("publisher", "Yayıncı", 170, "w"), ("size", "Boyut", 80, "e"), ("date", "Tarih", 90, "w")], 8)
        frame.pack(fill="x", pady=(0, 4))
        self._tb_status(card, self.tb_prog_status_var)
        self._tb_button_row(card, [("🔄 LİSTEYİ YENİLE", self.tb_prog_refresh, self.palette["ACCENT"]),
                                   ("🗑 KALDIRICIYI AÇ", self.tb_prog_uninstall, self.palette["RED"])])

    def tb_prog_refresh(self):
        def done(rows):
            self.tb_prog_rows = rows
            self._tb_render_programs()
        self._tb_run("prog", tbf.list_installed_programs, done, self.tb_prog_status_var, "Programlar okunuyor…")

    def _tb_render_programs(self):
        tree = self.tb_trees.get("prog")
        if tree is None or not tree.winfo_exists():
            return
        needle = self.tb_prog_filter_var.get().strip().casefold()
        visible = [(i, p) for i, p in enumerate(self.tb_prog_rows) if not needle or needle in p["name"].casefold() or needle in p["publisher"].casefold()]
        tree.delete(*tree.get_children())
        for index, program in visible[:400]:
            tree.insert("", "end", iid=str(index), values=(program["name"], program["version"], program["publisher"],
                                                           tbf.fmt_size(program["size"]) if program["size"] else "—", program["date"]))
        if not self.tb_prog_rows:
            self.tb_prog_status_var.set("Program listesi okunamadı (yalnızca Windows'ta çalışır).")
            return
        known = sum(p["size"] for p in self.tb_prog_rows)
        self.tb_prog_status_var.set(f"{len(visible)}/{len(self.tb_prog_rows)} program • bildirilen toplam boyut {tbf.fmt_size(known)}"
                                    + (" • ilk 400 gösteriliyor" if len(visible) > 400 else ""))

    def tb_prog_uninstall(self):
        tree = self.tb_trees.get("prog")
        if tree is None or not tree.selection():
            self.tb_prog_status_var.set("Önce listeden bir program seç.")
            return
        program = self.tb_prog_rows[int(tree.selection()[0])]
        if not program["uninstall"]:
            self.tb_prog_status_var.set(f"{program['name']} için kaldırıcı bilgisi yok; Windows Ayarları > Uygulamalar'dan kaldırabilirsin.")
            return
        if not messagebox.askyesno(APP_NAME, f"{program['name']} için kaldırıcı açılsın mı?\n\nKaldırma işlemini kaldırıcı penceresinde onaylaman gerekir.", parent=self.root):
            return
        try:
            subprocess.Popen(program["uninstall"], shell=True)
            self.tb_prog_status_var.set(f"{program['name']} kaldırıcısı açıldı.")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Kaldırıcı açılamadı:\n{exc}", parent=self.root)

    # ---------------------------------------------------------------- 20) son hatalar
    def _tb_card_errors(self, parent):
        card = self._tb_new_card(parent, "SON HATALAR (OLAY GÜNLÜĞÜ)", "ÇÖKME, MAVİ EKRAN VE DONANIM İZLERİ")
        ttk.Combobox(card, textvariable=self.tb_err_hours_var, values=["6 saat", "24 saat", "72 saat", "7 gün"], width=10, state="readonly").pack(anchor="w", pady=(0, 6))
        frame, tree = self._tb_tree(card, "err", [("level", "Düzey", 60, "w"), ("source", "Kaynak", 190, "w"), ("id", "Kimlik", 55, "e"),
                                                  ("count", "Sayı", 45, "e"), ("last", "Son", 125, "w"), ("text", "Açıklama", 260, "w")], 8)
        frame.pack(fill="x", pady=(0, 4))
        tree.bind("<<TreeviewSelect>>", lambda _e: self._tb_err_show())
        self._tb_status(card, self.tb_err_status_var)
        self._tb_button_row(card, [("🔎 HATALARI TARA", self.tb_err_scan, self.palette["ACCENT"])])

    def tb_err_scan(self):
        text = self.tb_err_hours_var.get()
        hours = 168 if "gün" in text else int(text.split()[0])

        def done(events):
            if events is None:
                self.tb_err_status_var.set("Olay günlüğü okunamadı (PowerShell ve yönetici izni gerekir).")
                return
            self.tb_err_groups = tbf.group_errors(events)
            tree = self.tb_trees.get("err")
            if tree is not None and tree.winfo_exists():
                tree.delete(*tree.get_children())
                for index, group in enumerate(self.tb_err_groups[:300]):
                    tree.insert("", "end", iid=str(index), values=(
                        "Kritik" if group["level"] == 1 else "Hata", group["source"].replace("Microsoft-Windows-", ""), group["id"], group["count"], group["last"][:16],
                        group["hint"] or group["message"]), tags=("bad",) if group["level"] == 1 else (("warn",) if group["hint"] else ()))
            critical = sum(g["count"] for g in self.tb_err_groups if g["level"] == 1)
            self.tb_err_status_var.set(f"{len(events)} olay • {critical} kritik • {len(self.tb_err_groups)} farklı kaynak/kimlik. Bir satırı seçince ayrıntı burada görünür."
                                       if events else "Seçilen aralıkta kritik veya hata düzeyinde olay yok ✓")
            self._append_log("Olay günlüğü: " + self.tb_err_status_var.get())
        self._tb_run("err", lambda: tbf.recent_errors(hours), done, self.tb_err_status_var, "Olay günlüğü okunuyor…")

    def _tb_err_show(self):
        tree = self.tb_trees.get("err")
        if tree is None or not tree.selection():
            return
        group = self.tb_err_groups[int(tree.selection()[0])]
        self.tb_err_status_var.set(f"{group['source']} ({group['id']}): {group['hint'] or group['message']}"[:400])

    # ---------------------------------------------------------------- 21) zamanlanmış görevler
    def _tb_card_tasks(self, parent):
        card = self._tb_new_card(parent, "ZAMANLANMIŞ GÖREVLER", "MICROSOFT DIŞI GÖREVLER • ŞÜPHELİLERİ İŞARETLER")
        frame, tree = self._tb_tree(card, "tasks", [("name", "Görev", 170, "w"), ("state", "Durum", 60, "w"),
                                                    ("note", "Değerlendirme", 250, "w"), ("command", "Komut", 250, "w")], 8)
        frame.pack(fill="x", pady=(0, 4))
        tree.bind("<<TreeviewSelect>>", lambda _e: self._tb_task_show())
        self._tb_status(card, self.tb_task_status_var)
        self._tb_button_row(card, [("🔄 YENİLE", self.tb_task_refresh, self.palette["ACCENT"]),
                                   ("⏯ SEÇİLİYİ AÇ / KAPAT", self.tb_task_toggle, self.palette["ACCENT_2"])])

    def tb_task_refresh(self):
        def done(rows):
            if rows is None:
                self.tb_task_status_var.set("Görevler okunamadı (PowerShell gerekir).")
                return
            self.tb_task_rows = rows
            tree = self.tb_trees.get("tasks")
            if tree is not None and tree.winfo_exists():
                tree.delete(*tree.get_children())
                tags = {"bad": ("bad",), "warn": ("warn",), "info": ("dim",), "ok": ()}
                for index, task in enumerate(rows[:300]):
                    tree.insert("", "end", iid=str(index), values=(task["name"], "Açık" if task["enabled"] else "Kapalı", task["note"] or "—", task["command"]),
                                tags=("dim",) if not task["enabled"] else tags.get(task["level"], ()))
            bad = sum(1 for t in rows if t["level"] == "bad")
            warn = sum(1 for t in rows if t["level"] == "warn")
            self.tb_task_status_var.set(f"{len(rows)} Microsoft dışı görev" + (f" • ⚠ {bad} şüpheli (kırmızı)" if bad else "") + (f" • {warn} dikkat (vurgulu)" if warn else "")
                                        + ("" if bad or warn else " • şüpheli görev yok ✓"))
        self._tb_run("tasks", tbf.list_scheduled_tasks, done, self.tb_task_status_var, "Görevler okunuyor…")

    def _tb_task_show(self):
        tree = self.tb_trees.get("tasks")
        if tree is None or not tree.selection():
            return
        task = self.tb_task_rows[int(tree.selection()[0])]
        self.tb_task_status_var.set(f"{task['path']}{task['name']} — {task['note'] or 'normal görünüyor'}: {task['command']}"[:400])

    def tb_task_toggle(self):
        tree = self.tb_trees.get("tasks")
        if tree is None or not tree.selection():
            self.tb_task_status_var.set("Önce listeden bir görev seç.")
            return
        task = self.tb_task_rows[int(tree.selection()[0])]
        enable = not task["enabled"]
        if not messagebox.askyesno(APP_NAME, f"{task['name']} görevi {'etkinleştirilsin' if enable else 'devre dışı bırakılsın'} mı?", parent=self.root):
            return

        def done(result):
            ok, text = result
            self.tb_task_status_var.set(("✓ " if ok else "") + text)
            self._append_log(text)
            if ok:
                self.tb_task_refresh()
        self._tb_run("tasks_set", lambda: tbf.set_task_enabled(task["path"], task["name"], enable), done, self.tb_task_status_var, "Güncelleniyor…")

    # ---------------------------------------------------------------- 22) ağdaki cihazlar
    def _tb_card_lan(self, parent):
        card = self._tb_new_card(parent, "AĞDAKİ CİHAZLAR", "YALNIZCA BAĞLI OLDUĞUN YEREL AĞ")
        self._tb_note(card, "Bağlı olduğun yerel ağdaki (örn. 192.168.1.x) cihazları bulur. İnternete paket göndermez; "
                            "yalnızca özel ağlarda çalışır. Sadece kendi ağında kullan.")
        frame, tree = self._tb_tree(card, "lan", [("ip", "IP adresi", 120, "w"), ("host", "Ad", 190, "w"),
                                                  ("mac", "MAC adresi", 140, "w"), ("note", "Not", 280, "w")], 8)
        frame.pack(fill="x", pady=(0, 4))
        self._tb_status(card, self.tb_lan_status_var)
        self._tb_button_row(card, [("📡 AĞI TARA", self.tb_lan_scan, self.palette["ACCENT"]),
                                   ("⏹ DURDUR", lambda: self.tb_lan_cancel.set(), self.palette["RED"])])

    def tb_lan_scan(self):
        self.tb_lan_cancel.clear()

        def done(result):
            tree = self.tb_trees.get("lan")
            if tree is not None and tree.winfo_exists():
                tree.delete(*tree.get_children())
            if result.get("error"):
                self.tb_lan_status_var.set(result["error"])
                return
            if result.get("cancelled"):
                self.tb_lan_status_var.set("Tarama durduruldu.")
                return
            for device in result["devices"]:
                note = "Bu bilgisayar" if device.get("self") else ("Rastgele MAC — telefon/tablet olabilir" if device["random_mac"] else "")
                tree.insert("", "end", values=(device["ip"], device["hostname"] or "—", device["mac"] or "—", note), tags=("good",) if device.get("self") else ())
            self.tb_lan_status_var.set(f"{len(result['devices']) - 1} cihaz bulundu (+ bu bilgisayar) • ağ: {result['local_ip']}/24")
            self._append_log("Ağ taraması: " + self.tb_lan_status_var.get())
        self._tb_run("lan", lambda: tbf.scan_lan(cancel=self.tb_lan_cancel.is_set,
                                                 progress=lambda n, total: self._tb_ui(self.tb_lan_status_var.set, f"Taranıyor… {n}/{total}")),
                     done, self.tb_lan_status_var, "Ağ taranıyor, bu yaklaşık 10-20 saniye sürer…")

    # ---------------------------------------------------------------- 23) ping ve traceroute
    def _tb_card_ping(self, parent):
        card = self._tb_new_card(parent, "PING VE YOL İZLEME", "GECİKME, KAYIP VE İZLENEN YOL")
        self._tb_entry(card, self.tb_ping_host_var).pack(fill="x", ipady=6, pady=(0, 4))
        self._tb_button_row(card, [("📶 PING TESTİ", self.tb_ping_start, self.palette["ACCENT"]),
                                   ("🧭 YOL İZLE", self.tb_trace_start, self.palette["ACCENT_2"]),
                                   ("⏹ DURDUR", lambda: self.tb_ping_cancel.set(), self.palette["RED"])])
        frame, tree = self._tb_tree(card, "trace", [("hop", "Atlama", 60, "e"), ("ip", "Adres", 170, "w"),
                                                    ("avg", "Gecikme", 90, "e"), ("bar", "", 380, "w")], 7)
        frame.pack(fill="x", pady=(6, 4))
        self._tb_status(card, self.tb_ping_status_var)

    def tb_ping_start(self):
        host = self.tb_ping_host_var.get().strip()
        self.tb_ping_cancel.clear()

        def work():
            result = tbf.tcp_ping(host, 443, 8, cancel=self.tb_ping_cancel.is_set,
                                  progress=lambda n, total: self._tb_ui(self.tb_ping_status_var.set, f"Ping… {n}/{total}"))
            if not result.get("error") and result["received"] == 0 and not self.tb_ping_cancel.is_set():
                result = tbf.tcp_ping(host, 80, 8, cancel=self.tb_ping_cancel.is_set)
            return result

        def done(result):
            if result.get("error"):
                self.tb_ping_status_var.set(result["error"])
                return
            if result["received"] == 0:
                self.tb_ping_status_var.set(f"{result['host']} yanıt vermedi (%100 kayıp). Sunucu TCP {result['port']} portunu kapalı tutuyor olabilir.")
                return
            self.tb_ping_status_var.set(
                f"{result['host']} (TCP {result['port']}) • {result['sent']} deneme • kayıp %{result['loss_pct']:g} • "
                f"en düşük {result['min']:g} / ortalama {result['avg']:g} / en yüksek {result['max']:g} ms • sapma {result['jitter']:g} ms")
            self._append_log("Ping: " + self.tb_ping_status_var.get())
        self._tb_run("ping", work, done, self.tb_ping_status_var, "Ping başlıyor… (ICMP değil, TCP bağlantı süresi ölçülür)")

    def tb_trace_start(self):
        host = self.tb_ping_host_var.get().strip()
        self.tb_ping_cancel.clear()
        tree = self.tb_trees.get("trace")
        if tree is not None and tree.winfo_exists():
            tree.delete(*tree.get_children())

        def add_hop(hop):
            tree = self.tb_trees.get("trace")
            if tree is None or not tree.winfo_exists():
                return
            avg = hop["avg"]
            tree.insert("", "end", values=(hop["hop"], hop["ip"] or "* * *", f"{avg:g} ms" if avg is not None else "—",
                                           "▮" * min(40, max(1, round(avg / 5))) if avg is not None else "zaman aşımı"),
                        tags=("dim",) if avg is None else ())
            self.tb_ping_status_var.set(f"Yol izleniyor… {hop['hop']}. atlama")

        def done(result):
            if result.get("error"):
                self.tb_ping_status_var.set(result["error"])
            elif result["cancelled"]:
                self.tb_ping_status_var.set("Yol izleme durduruldu.")
            else:
                self.tb_ping_status_var.set(f"Yol izleme tamamlandı • {len(result['hops'])} atlama.")
        self._tb_run("trace", lambda: tbf.traceroute(host, cancel=self.tb_ping_cancel.is_set,
                                                     on_hop=lambda h: self._tb_ui(add_hop, h)),
                     done, self.tb_ping_status_var, "Yol izleme başlıyor…")

    # ---------------------------------------------------------------- 24) disk optimizasyonu
    def _tb_card_optimize(self, parent):
        card = self._tb_new_card(parent, "DİSK OPTİMİZASYONU", "SSD İÇİN TRIM • HDD İÇİN BİRLEŞTİRME")
        self._tb_note(card, "Windows'un kendi aracı disk türünü kendisi algılar: SSD'lerde yalnızca TRIM yapılır (saniyeler sürer), "
                            "HDD'lerde birleştirme yapılır (saatler sürebilir).")
        drives = tbf.list_fixed_drives()
        values = [f"{d['letter']}:  —  {tbf.fmt_size(d['free'])} boş / {tbf.fmt_size(d['total'])}" for d in drives] or ["Sürücü bulunamadı"]
        if not self.tb_opt_drive_var.get() or self.tb_opt_drive_var.get() not in values:
            self.tb_opt_drive_var.set(values[0])
        ttk.Combobox(card, textvariable=self.tb_opt_drive_var, values=values, width=48, state="readonly").pack(anchor="w", pady=(0, 6))
        self._tb_status(card, self.tb_opt_status_var)
        self._tb_button_row(card, [("⚙ OPTİMİZE ET", self.tb_opt_start, self.palette["ACCENT"]),
                                   ("⏹ DURDUR", lambda: self.tb_opt_cancel.set(), self.palette["RED"])])

    def tb_opt_start(self):
        choice = self.tb_opt_drive_var.get()
        if not choice or choice[1:2] != ":":
            self.tb_opt_status_var.set("Önce bir sürücü seç.")
            return
        letter = choice[0]
        if not messagebox.askyesno(APP_NAME, f"{letter}: sürücüsü optimize edilsin mi?\n\nHDD ise bu işlem uzun sürebilir; istediğin an durdurabilirsin.", parent=self.root):
            return
        self.tb_opt_cancel.clear()

        def done(result):
            if result["cancelled"]:
                text = "Optimizasyon durduruldu."
            elif result["ok"]:
                text = f"✓ {letter}: optimize edildi. {result['text']}"
            else:
                text = f"Optimizasyon tamamlanamadı: {result['text'] or 'bilinmeyen hata (yönetici izni gerekir)'}"
            self.tb_opt_status_var.set(text[:400])
            self._append_log(text[:400])
        self._tb_run("opt", lambda: tbf.optimize_drive(letter, cancel=self.tb_opt_cancel.is_set,
                                                       on_line=lambda line: line.strip() and self._tb_ui(self.tb_opt_status_var.set, f"Çalışıyor… {line.strip()[:90]}")),
                     done, self.tb_opt_status_var, "Optimizasyon başlıyor…")

    # ---------------------------------------------------------------- 25) hızlı sorun giderici
    def _tb_card_troubleshoot(self, parent):
        card = self._tb_new_card(parent, "HIZLI SORUN GİDERİCİ", "SIK KARŞILAŞILAN SORUNLARIN KLASİK ÇÖZÜMLERİ")
        self._tb_note(card, "Her düğme bir onay ister. Yazıcı, simge, internet veya Windows Update ile ilgili takılmalarda sırayla dene.")
        self._tb_status(card, self.tb_fix_status_var)
        fixes = [
            ("🖨 YAZICI KUYRUĞUNU TEMİZLE", "Yazıcı kuyruğunu temizle", "Takılı kalan yazdırma işleri silinecek ve yazıcı servisi yeniden başlatılacak.", tbf.reset_print_queue),
            ("🖼 SİMGE ÖNBELLEĞİNİ YENİLE", "Simge önbelleğini yenile", "Windows Gezgini kısa süre kapanıp açılacak (masaüstü bir an kaybolur).", tbf.rebuild_icon_cache),
            ("🌐 AĞ YIĞINI SIFIRLA", "Ağ yığınını sıfırla", "Winsock ve IP yığını sıfırlanır; işlem sonrası bilgisayarı yeniden başlatman gerekir.", tbf.reset_network_stack),
            ("🔄 WINDOWS UPDATE ÖNBELLEĞİNİ SIFIRLA", "Windows Update önbelleğini sıfırla", "Güncelleme servisleri durdurulup önbellek klasörleri yeniden adlandırılacak.", tbf.reset_windows_update_cache),
        ]
        for pair in (fixes[:2], fixes[2:]):
            self._tb_button_row(card, [(label, (lambda n=name, w=warning, fn=func: self.tb_fix_run(n, w, fn)), self.palette["ACCENT"]) for label, name, warning, func in pair])

    def tb_fix_run(self, name, warning, func):
        if not messagebox.askyesno(APP_NAME, f"{name}\n\n{warning}\n\nDevam edilsin mi?", parent=self.root):
            return

        def done(result):
            ok, text = result
            self.tb_fix_status_var.set(("✓ " if ok else "⚠ ") + text)
            self._append_log(text)
        self._tb_run("fix", func, done, self.tb_fix_status_var, "Çalışıyor, lütfen bekle…")

    # ---------------------------------------------------------------- 26) güncelleme geçmişi
    def _tb_card_updates(self, parent):
        card = self._tb_new_card(parent, "WINDOWS GÜNCELLEME GEÇMİŞİ", "YÜKLÜ GÜNCELLEMELER (KB)")
        frame, tree = self._tb_tree(card, "upd", [("id", "Güncelleme", 110, "w"), ("desc", "Tür", 150, "w"),
                                                  ("date", "Tarih", 100, "w"), ("by", "Yükleyen", 330, "w")], 7)
        frame.pack(fill="x", pady=(0, 4))
        self._tb_status(card, self.tb_upd_status_var)
        self._tb_button_row(card, [("📋 LİSTELE", self.tb_upd_refresh, self.palette["ACCENT"]),
                                   ("⚙ WINDOWS UPDATE'İ AÇ", lambda: self._tb_open_uri("ms-settings:windowsupdate"), self.palette["ACCENT_2"]),
                                   ("📜 GEÇMİŞİ AÇ", lambda: self._tb_open_uri("ms-settings:windowsupdate-history"), self.palette["ACCENT_2"])])

    def tb_upd_refresh(self):
        def done(rows):
            if rows is None:
                self.tb_upd_status_var.set("Güncelleme listesi okunamadı (PowerShell gerekir).")
                return
            tree = self.tb_trees.get("upd")
            if tree is not None and tree.winfo_exists():
                tree.delete(*tree.get_children())
                for row in rows[:300]:
                    tree.insert("", "end", values=(row["id"], row["description"], row["date"] or "—", row["by"]))
            dated = [r for r in rows if r["date"]]
            if not rows:
                self.tb_upd_status_var.set("Yüklü güncelleme kaydı bulunamadı.")
            elif dated:
                try:
                    age = (dt.date.today() - dt.date.fromisoformat(dated[0]["date"])).days
                except ValueError:
                    age = None
                warn = " • ⚠ 90 günden eski, Windows Update'i kontrol et" if age is not None and age > 90 else ""
                self.tb_upd_status_var.set(f"{len(rows)} güncelleme • en son: {dated[0]['id']} ({dated[0]['date']}" + (f", {age} gün önce" if age is not None else "") + f"){warn}")
            else:
                self.tb_upd_status_var.set(f"{len(rows)} güncelleme listelendi.")
        self._tb_run("upd", tbf.list_hotfixes, done, self.tb_upd_status_var, "Güncelleme listesi okunuyor, bu birkaç saniye sürebilir…")

    def _scroll_page(self, title, subtitle, page_key):
        page = self._page()
        outer, holder = self._glass_card(page, title, subtitle)
        outer.pack(fill="both", expand=True)

        canvas = tk.Canvas(holder, bg=self.palette["PANEL"], highlightthickness=0, bd=0)
        scrollbar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        body = tk.Frame(canvas, bg=self.palette["PANEL"])
        window_id = canvas.create_window((0, 0), window=body, anchor="nw")

        def update_scrollregion(_event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def resize_inner(event):
            canvas.itemconfigure(window_id, width=max(1, event.width - 2))
            update_scrollregion()

        body.bind("<Configure>", update_scrollregion)
        canvas.bind("<Configure>", resize_inner)
        canvas.configure(yscrollcommand=scrollbar.set, yscrollincrement=34)
        canvas.pack(side="left", fill="both", expand=True, padx=(1, 5))
        scrollbar.pack(side="right", fill="y")
        self.scroll_canvases[page_key] = canvas
        return page, body

    def _build_gaming_page(self):
        page, body = self._scroll_page("OYUN MODU PANELİ", "ANİMASYONLU TOGGLE", "gaming")
        items = [("Game Mode", "Windows oyun odak ayarı.", "game_mode", self.palette["ACCENT"]), ("Game DVR Kapalı", "Arka plan oyun kaydını kapatır.", "game_dvr_off", self.palette["GREEN"]), ("HAGS", "Donanım hızlandırmalı GPU zamanlaması.", "hags", self.palette["ACCENT_2"]), ("Fare İvmesi Kapalı", "Daha tutarlı nişan hareketi.", "mouse_accel_off", self.palette["GREEN"]), ("Odak Asistanı Kapalı", "Focus Assist / sessiz saat zorlamasını kapatır.", "focus_assist_off", self.palette["GOLD"]), ("Power Throttling Kapalı", "Windows güç kısıtlamasını azaltır.", "power_throttle_off", self.palette["ACCENT"]), ("HPET Zorlamasını Temizle", "Zorlanmış BCD timer değerlerini kaldırır.", "hpet_cleanup", self.palette["RED"]), ("MSI Mode", "Desteklenen GPU girdilerinde MSI Mode dener.", "msi_mode", self.palette["ACCENT_2"]), ("Xbox Temizliği", "Xbox hizmetlerini kapatır ve paketleri kaldırmayı dener.", "xbox_cleanup", self.palette["RED"]), ("Tam Ekran Optimizasyonları Kapalı", "Bazı bilgisayarlarda Alt-Tab yaparken kısa süreli siyah ekran gelebilir. Deneysel ayardır.", "fullscreen_opt_off", self.palette["GOLD"]), ("MPO Kapat", "Bazı bilgisayarlarda Alt-Tab yaparken kısa süreli siyah ekran gelebilir. Deneysel ayardır.", "mpo_off", self.palette["RED"])]
        for title, description, key, accent in items: self._toggle_row(body, title, description, key, accent)
        self._mini_action(body, "🖥 ALT-TAB SİYAH EKRANI ONAR", self.repair_alt_tab_now, self.palette["ACCENT_2"])
        self._mini_action(body, "SEÇİLİ OYUN AYARLARINI UYGULA", self.start_apply_selected, self.palette["ACCENT"]); return page

    def _build_windows_page(self):
        page, body = self._scroll_page("WINDOWS AYARLARI PANELİ", "GÜVENLİ VE GERİ ALINABİLİR", "windows")
        notice = tk.Frame(body, bg=self.palette["GLASS"], highlightbackground=self.palette["GREEN"], highlightthickness=1)
        notice.pack(fill="x", pady=(0, 10))
        tk.Label(notice, text="✓ GÖREV ÇUBUĞU HİZALAMASI KORUNUR", bg=self.palette["GLASS"], fg=self.palette["GREEN"], font=("Segoe UI Semibold", 9, "bold")).pack(anchor="w", padx=12, pady=(9, 2))
        tk.Label(notice, text="Program simgeleri sola veya ortaya taşımaz; kullanıcının mevcut hizalamasına dokunmaz. Mikrofon, kamera, genel bildirim izinleri ve masaüstü duvar kağıdı korunur. Kişisel, oyun veya sistem dosyalarını silmez.", bg=self.palette["GLASS"], fg=self.palette["MUTED"], font=("Segoe UI", 8), wraplength=800, justify="left").pack(anchor="w", padx=12, pady=(0, 9))
        self._mini_action(
            body,
            "🧩 SÜRÜCÜ MERKEZİNİ AÇ",
            lambda: self.show_page("drivers"),
            self.palette["ACCENT"],
        )
        self._mini_action(
            body,
            "🎙 MİKROFON / KAMERA / BİLDİRİMLERİ ONAR",
            self.repair_communication_now,
            self.palette["GREEN"],
        )
        self._mini_action(
            body,
            "🖼 DUVAR KAĞIDINI KORU / YENİDEN UYGULA",
            self.start_repair_wallpaper,
            self.palette["ACCENT_2"],
        )
        items = [("Karanlık Windows Teması", "Windows uygulama ve sistem temasını koyu yapar.", "dark_theme", self.palette["ACCENT"]), ("Uzun Dosya Yolları", "Uzun yol desteğini etkinleştirir.", "long_paths", self.palette["GREEN"]), ("Dosya Uzantılarını Göster", "Bilinen dosya uzantılarını görünür yapar.", "file_extensions", self.palette["ACCENT_2"]), ("Gizli Dosyaları Göster", "Gizli ve sistem öğelerini görünür yapar.", "hidden_files", self.palette["GOLD"]), ("Kilit Ekranını Kapat", "Desteklenen Windows sürümlerinde kilit ekranını kapatır.", "lock_screen_off", self.palette["RED"]), ("Başlat Bing Aramasını Kapat", "Web arama önerilerini azaltır.", "bing_search_off", self.palette["ACCENT"]), ("Başlat Önerilerini Kapat", "Önerilen içerikleri gizler.", "recommendations_off", self.palette["GREEN"]), ("Görev Çubuğunda Arama Simgesi", "Arama kutusu yerine yalnızca simge bırakır.", "taskbar_search_icon", self.palette["ACCENT_2"]), ("Görev Görünümünü Gizle", "Task View düğmesini gizler.", "taskview_off", self.palette["GOLD"]), ("Num Lock Açık Başlasın", "Oturum açılışında Num Lock'u etkinleştirir.", "numlock_on", self.palette["ACCENT"]), ("Yapışkan / Filtre / Geçiş Tuşları Kapalı", "Oyun sırasında erişilebilirlik kısayolu açılmasını azaltır.", "sticky_keys_off", self.palette["GREEN"]), ("Görev Çubuğu Rozetleri Kapalı", "Uygulama bildirim rozetlerini gizler.", "taskbar_badges_off", self.palette["ACCENT_2"]), ("Aero Shake Kapalı", "Pencere sallayınca diğerlerini küçültmeyi kapatır.", "aero_shake_off", self.palette["GOLD"]), ("Uygulama Başlatma Takibi Kapalı", "Başlat menüsü uygulama takip verisini azaltır.", "app_tracking_off", self.palette["RED"]), ("Explorer Senkron Reklamları Kapalı", "Gezgin senkron sağlayıcı bildirimlerini gizler.", "sync_ads_off", self.palette["ACCENT"]), ("Şeffaflık Kapalı", "Windows şeffaflık efektlerini kapatır.", "transparency_off", self.palette["GREEN"]), ("Widgets Kapalı", "Görev çubuğu Widgets düğmesini gizler.", "widgets_off", self.palette["ACCENT_2"]), ("Copilot Düğmesi Kapalı", "Görev çubuğu Copilot düğmesini gizler.", "copilot_off", self.palette["GOLD"]), ("Sağ Tıkta Görevi Sonlandır", "Desteklenen Windows 11 sürümlerinde görev çubuğu menüsüne ekler.", "end_task_menu", self.palette["RED"]),
            ("Oturum Açma Bulanıklığı Kapalı", "Giriş ekranındaki akrilik bulanıklığı kaldırır.", "logon_blur_off", self.palette["ACCENT"]),
            ("Windows Spot Işığı Kapalı", "Kilit ekranı ve masaüstü Spotlight içeriklerini kapatır.", "windows_spotlight_off", self.palette["GREEN"]),
            ("Bildirim Alanı Simgeleri Daima Görünsün", "Tepsi simgelerinin otomatik gizlenmesini kapatır.", "tray_icons_always", self.palette["RED"]),
            ("Explorer Ayrı İşlemde Çalışsın", "Klasör pencerelerini ayrı explorer işleminde çalıştırır.", "explorer_separate_process", self.palette["ACCENT"]),
            ("Başlıkta Tam Dosya Yolu", "Explorer başlığında klasörün tam yolunu gösterir.", "full_path_title", self.palette["GREEN"]),
            ("Otomatik Kullan Kapalı", "USB ve çıkarılabilir sürücülerde AutoPlay'i kapatır.", "autoplay_off", self.palette["ACCENT_2"]),
            ("Reklam Kimliği Kapalı", "Windows kişiselleştirilmiş reklam kimliğini kapatır.", "advertising_id_off", self.palette["GOLD"]),
            ("Paylaşılan Deneyimler Kapalı", "Cihazlar arası paylaşılan deneyimleri kapatır.", "shared_experiences_off", self.palette["RED"]),
            ("Edge Arka Planı Kapalı", "Startup Boost, arka plan modu ve ilk çalıştırma ekranını kapatır.", "edge_background_off", self.palette["ACCENT"]),
            ("Cihaz Meta Verisi İndirmesi Kapalı", "Üretici simgesi ve cihaz bilgisinin internetten çekilmesini engeller.", "device_metadata_off", self.palette["GREEN"]),
            ("Windows Karşılama Deneyimi Kapalı", "Güncelleme sonrası öneri ve hoş geldiniz ekranlarını azaltır.", "welcome_experience_off", self.palette["ACCENT_2"]),
            ("Hızlı Başlatma Kapalı", "Windows Fast Startup özelliğini kapatır; hazırda bekletme dosyasını silmez.", "fast_startup_off", self.palette["GOLD"]),
            ("Windows Update Sürücüleri Kapalı", "Windows Update üzerinden otomatik sürücü dağıtımını engeller.", "driver_updates_off", self.palette["RED"]),
            ("Microsoft Store Otomatik Güncelleme Kapalı", "Store uygulamalarının otomatik güncellenmesini kapatır.", "store_auto_updates_off", self.palette["ACCENT"]),
            ("SSD TRIM Açık", "NTFS DeleteNotify değerini etkinleştirir; SSD desteklemiyorsa Windows işlemi atlar.", "trim_enable", self.palette["GREEN"]),
            ("NVMe AC Maksimum Performans", "T-Booster güç planında NVMe düşük güç geçiş toleransını 0 ms ve aktif güç seviyesini %100 yapar.", "nvme_ac_performance", self.palette["ACCENT"]),
            ("NTFS Yüksek Dosya Önbelleği — Deneysel", "fsutil memoryusage=2 uygular; fazla RAM tüketebileceği için Ultra Boost'ta otomatik açılmaz.", "ntfs_memoryusage_2", self.palette["RED"])]
        for title, description, key, accent in items:
            self._toggle_row(body, title, description, key, accent)
        self._mini_action(
            body,
            "🔎 ARAMA DİZİNİ SEÇENEKLERİNİ AÇ",
            self.open_indexing_options,
            self.palette["GOLD"],
        )
        self._mini_action(
            body,
            "💾 SANAL BELLEK / PAGEFILE AYARLARINI AÇ",
            self.open_pagefile_settings,
            self.palette["ACCENT_2"],
        )
        self._mini_action(
            body,
            "SEÇİLİ WINDOWS AYARLARINI UYGULA",
            self.start_apply_selected,
            self.palette["ACCENT"],
        )
        return page

    def repair_alt_tab_now(self):
        try:
            result = repair_alt_tab_display(self._append_log)
            applied = int((result or {}).get("applied", 0))
            self.option_vars.get("mpo_off", tk.BooleanVar(value=False)).set(False)
            self.option_vars.get("fullscreen_opt_off", tk.BooleanVar(value=False)).set(False)
            self.status_var.set("Alt-Tab siyah ekran ayarları onarıldı")
            self.verify_var.set(f"Görüntü varsayılanları onarıldı: {applied} adım")
            messagebox.showinfo(
                APP_NAME,
                "Tam ekran optimizasyonları ve DWM/MPO ayarları Windows varsayılanına döndürüldü.\n\n"
                "Valorant'ı tamamen kapatıp yeniden aç. En hızlı geçiş için oyunda Görüntü Modu'nu 'Pencereli Tam Ekran' seçebilirsin.",
            )
        except Exception as exc:
            messagebox.showerror(
                APP_NAME,
                "Alt-Tab görüntü ayarları onarılamadı:\n\n" + str(exc),
            )

    def repair_communication_now(self):
        try:
            result = repair_communication_features(self._append_log)
            applied = int((result or {}).get("applied", 0))
            self.status_var.set(
                "Mikrofon, kamera ve bildirimler korundu"
            )
            self.verify_var.set(
                f"İletişim izinleri onarıldı: {applied} ayar"
            )
            messagebox.showinfo(
                APP_NAME,
                "Mikrofon, kamera ve Windows bildirimleri açık/izinli duruma getirildi.\n\n"
                "Uygulamaları yeniden açman veya Windows oturumunu kapatıp açman gerekebilir.",
            )
        except Exception as exc:
            messagebox.showerror(
                APP_NAME,
                "İletişim izinleri onarılamadı:\n\n" + str(exc),
            )

    def open_indexing_options(self):
        messagebox.showinfo(
            APP_NAME,
            "Dizinleme Seçenekleri açılacak.\n\n"
            "Yalnızca Başlat menüsü uygulamalarını tutmak istiyorsan "
            "Değiştir bölümünden büyük kullanıcı klasörlerini kaldır; "
            "Windows Search hizmetini tamamen kapatma.",
        )
        core.run_command(
            ["control.exe", "/name", "Microsoft.IndexingOptions"],
            timeout=15,
        )

    def open_pagefile_settings(self):
        messagebox.showinfo(
            APP_NAME,
            "Gelişmiş Sistem Özellikleri açılacak.\n\n"
            "Performans > Ayarlar > Gelişmiş > Sanal Bellek yolunu kullan. "
            "Pagefile'ı yalnızca gerçekten ayrı bir fiziksel diske taşı. "
            "C: üzerinde küçük veya sistem yönetimli bir pagefile bırakmak "
            "çökme dökümleri ve uyumluluk için daha güvenlidir.",
        )
        core.run_command(
            ["SystemPropertiesAdvanced.exe"],
            timeout=15,
        )

    def _build_driver_page(self):
        page, body = self._scroll_page("SÜRÜCÜ MERKEZİ", "YALNIZCA RESMÎ ÜRETİCİ SAYFALARI", "drivers")
        notice = tk.Frame(body, bg=self.palette["GLASS"], highlightbackground=self.palette["GREEN"], highlightthickness=1)
        notice.pack(fill="x", pady=(0, 12))
        tk.Label(notice, text="✓ DONANIMA GÖRE RESMÎ SÜRÜCÜ YÖNLENDİRMESİ", bg=self.palette["GLASS"], fg=self.palette["GREEN"], font=("Segoe UI Semibold", 10, "bold")).pack(anchor="w", padx=14, pady=(10, 3))
        tk.Label(notice, text="Program üçüncü taraf driver sitesi kullanmaz. Sürücüyü sessizce kurmaz ve BIOS güncellemez; tespit edilen üreticinin resmî indirme sayfasını açar.", bg=self.palette["GLASS"], fg=self.palette["MUTED"], font=("Segoe UI", 9), wraplength=840, justify="left").pack(anchor="w", padx=14, pady=(0, 10))

        gpu_outer, gpu_body = self._glass_card(body, "EKRAN KARTI SÜRÜCÜSÜ", "NVIDIA / AMD / INTEL")
        gpu_outer.pack(fill="x", pady=8)
        gpu_head = tk.Frame(gpu_body, bg=self.palette["PANEL"])
        gpu_head.pack(fill="x", pady=(4, 8))
        self.gpu_brand_label = tk.Label(
            gpu_head,
            text="GPU",
            bg=self.palette["PANEL_2"],
            fg=self.palette["TEXT"],
            width=66,
            height=66,
            compound="center",
        )
        self.gpu_brand_label.pack(side="left", padx=(0, 12))
        gpu_text = tk.Frame(gpu_head, bg=self.palette["PANEL"])
        gpu_text.pack(side="left", fill="x", expand=True)
        tk.Label(
            gpu_text,
            textvariable=self.driver_vars["gpu"],
            bg=self.palette["PANEL"],
            fg=self.palette["TEXT"],
            font=("Segoe UI Semibold", 10),
            wraplength=720,
            justify="left",
        ).pack(anchor="w", pady=(4, 4))
        tk.Label(
            gpu_text,
            textvariable=self.driver_vars["gpu_route"],
            bg=self.palette["PANEL"],
            fg=self.palette["MUTED"],
            font=("Segoe UI", 9),
            wraplength=720,
            justify="left",
        ).pack(anchor="w")
        self._mini_action(
            gpu_body,
            "🎮 EKRAN KARTI SÜRÜCÜSÜNÜ AÇ",
            self.open_gpu_driver_pages,
            self.palette["ACCENT_2"],
        )
        self._mini_action(
            gpu_body,
            "⚡ NVIDIA MAKSİMUM PERFORMANS AYARLARINI UYGULA",
            self.start_nvidia_performance,
            self.palette["GREEN"],
        )
        self._mini_action(
            gpu_body,
            "AMD MAKSİMUM PERFORMANS AYARLARINI UYGULA",
            self.start_amd_performance,
            self.palette["RED"],
        )
        self._mini_action(
            gpu_body,
            "🔵 INTEL MAKSİMUM PERFORMANS AYARLARINI UYGULA",
            self.start_intel_performance,
            self.palette["ACCENT_2"],
        )

        board_outer, board_body = self._glass_card(body, "ANAKART SÜRÜCÜLERİ", "CHIPSET / LAN / SES / WI-FI")
        board_outer.pack(fill="x", pady=8)
        board_head = tk.Frame(board_body, bg=self.palette["PANEL"])
        board_head.pack(fill="x", pady=(4, 8))
        self.board_brand_label = tk.Label(
            board_head,
            text="MB",
            bg=self.palette["PANEL_2"],
            fg=self.palette["TEXT"],
            width=66,
            height=66,
            compound="center",
        )
        self.board_brand_label.pack(side="left", padx=(0, 12))
        board_text_box = tk.Frame(board_head, bg=self.palette["PANEL"])
        board_text_box.pack(side="left", fill="x", expand=True)
        tk.Label(
            board_text_box,
            textvariable=self.driver_vars["board"],
            bg=self.palette["PANEL"],
            fg=self.palette["TEXT"],
            font=("Segoe UI Semibold", 10),
            wraplength=720,
            justify="left",
        ).pack(anchor="w", pady=(4, 4))
        tk.Label(
            board_text_box,
            textvariable=self.driver_vars["board_route"],
            bg=self.palette["PANEL"],
            fg=self.palette["MUTED"],
            font=("Segoe UI", 9),
            wraplength=720,
            justify="left",
        ).pack(anchor="w")
        self._mini_action(
            board_body,
            "🧩 ANAKART SÜRÜCÜ SAYFASINI AÇ",
            self.open_motherboard_driver_page,
            self.palette["GREEN"],
        )

        all_outer, all_body = self._glass_card(body, "SIRALI YÖNLENDİRME", "GPU → ANAKART")
        all_outer.pack(fill="x", pady=8)
        tk.Label(all_body, textvariable=self.driver_vars["status"], bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left").pack(anchor="w", pady=(4, 8))
        self._mini_action(all_body, "⬇ EKRAN KARTI VE ANAKART SAYFALARINI SIRAYLA AÇ", self.open_all_driver_pages, self.palette["GOLD"])
        self._mini_action(all_body, "↻ DONANIMI YENİDEN ALGILA", self._start_driver_probe, self.palette["ACCENT"])
        self._mini_action(all_body, "← WINDOWS AYARLARINA DÖN", lambda: self.show_page("windows"), self.palette["MUTED"])
        if self.driver_data.get("ok"):
            gpu_vendors = self.driver_data.get("gpu_vendors") or ["unknown"]
            self._set_driver_brand_label(self.gpu_brand_label, gpu_vendors[0])
            self._set_driver_brand_label(self.board_brand_label, self.driver_data.get("board_vendor", "unknown"))
        return page

    def _open_official_driver_url(self, url, description):
        from urllib.parse import urlparse
        try:
            host = (urlparse(url).hostname or "").casefold()
            allowed = any(host == domain or host.endswith("." + domain) for domain in OFFICIAL_DRIVER_HOSTS)
            if not allowed:
                raise RuntimeError("Resmî alan adı doğrulanamadı.")
            opened = webbrowser.open(url, new=2)
            if not opened and hasattr(os, "startfile"):
                os.startfile(url)
            self._append_log(f"{description} açıldı: {url}")
            return True
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"{description} açılamadı:\n{exc}")
            return False

    def _copy_board_model(self):
        model = str(self.driver_data.get("board_model") or "").strip()
        if not model or model.casefold() == "bilinmiyor":
            return
        try:
            self.root.clipboard_clear(); self.root.clipboard_append(model); self.root.update()
            self._append_log(f"Anakart modeli panoya kopyalandı: {model}")
        except Exception as exc:
            core.log_line(f"Anakart modeli panoya kopyalanamadı: {exc}")

    def open_gpu_driver_pages(self):
        if not self.driver_data.get("ok"):
            messagebox.showwarning(APP_NAME, "Donanım algılama tamamlanmadı. Önce yeniden algılamayı çalıştır.")
            return
        vendors = self.driver_data.get("gpu_vendors") or []
        if not vendors:
            messagebox.showwarning(APP_NAME, "NVIDIA, AMD veya Intel ekran kartı üreticisi algılanamadı.")
            return
        labels = {"nvidia": "NVIDIA resmî sürücü sayfası", "amd": "AMD resmî otomatik algılama / sürücü sayfası", "intel": "Intel Driver & Support Assistant"}
        for index, vendor in enumerate(vendors):
            url = GPU_DRIVER_URLS.get(vendor)
            if not url:
                continue
            if index == 0:
                self._open_official_driver_url(url, labels[vendor])
            else:
                self.root.after(900 * index, lambda target=url, label=labels[vendor]: self._open_official_driver_url(target, label))
        self.driver_vars["status"].set(f"{len(vendors)} ekran kartı üreticisinin resmî sayfası açılıyor.")

    def open_motherboard_driver_page(self):
        if not self.driver_data.get("ok"):
            messagebox.showwarning(APP_NAME, "Anakart bilgisi henüz algılanmadı.")
            return
        url = motherboard_support_url(self.driver_data)
        manufacturer = self.driver_data.get("board_manufacturer", "Bilinmiyor")
        model = self.driver_data.get("board_model", "Bilinmiyor")
        if not url:
            messagebox.showwarning(APP_NAME, f"Anakart üreticisi için güvenli resmî destek adresi eşleştirilemedi.\n\nÜretici: {manufacturer}\nModel: {model}")
            return
        self._copy_board_model()
        if self._open_official_driver_url(url, f"{manufacturer} resmî anakart destek sayfası"):
            self.driver_vars["status"].set(f"{manufacturer} destek sayfası açıldı. Model panoya kopyalandı: {model}")

    def open_all_driver_pages(self):
        if not self.driver_data.get("ok"):
            messagebox.showwarning(APP_NAME, "Donanım algılama tamamlanmadı.")
            return
        self.open_gpu_driver_pages()
        self.root.after(1400, self.open_motherboard_driver_page)

    def _build_tools_page(self):
        page, body = self._scroll_page(
            "PERFORMANS ARAÇLARI",
            "OYUN OTURUMU • ETHERNET • NVIDIA • BIOS",
            "tools",
        )

        game_outer, game = self._glass_card(body, "T-BOOSTER OYUN BAŞLATICI", "OTURUMLUK — OYUN KAPANINCA GERİ DÖNER")
        game_outer.pack(fill="x", pady=(0, 10))
        tk.Label(game, textvariable=self.game_exe_var, bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left").pack(anchor="w", pady=(4, 7))
        game_row = tk.Frame(game, bg=self.palette["PANEL"]); game_row.pack(fill="x", pady=4)
        tk.Label(game_row, text="İşlem önceliği:", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 9)).pack(side="left")
        priority = ttk.Combobox(game_row, textvariable=self.game_priority_var, values=("Normal Üstü", "Yüksek"), state="readonly", width=18)
        priority.pack(side="left", padx=8)
        self._mini_action(game, "🎯 OYUN EXE SEÇ", self.select_game_exe, self.palette["ACCENT"])
        self._mini_action(game, "🚀 T-BOOSTER OTURUMUYLA OYUNU BAŞLAT", self.start_game_session, self.palette["GREEN"])
        tk.Label(game, textvariable=self.game_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI", 8, "bold"), wraplength=820, justify="left").pack(anchor="w", pady=(5, 2))
        tk.Label(game, text="T-Booster güç planı ve oturumluk timer uygulanır. Oyun kapanınca önceki güç planı ve timer isteği geri bırakılır. Oyun kendi launcher'ını açıp kapanırsa oturum erken tamamlanabilir.", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8), wraplength=820, justify="left").pack(anchor="w", pady=(0, 5))

        net_outer, net = self._glass_card(body, "ETHERNET DÜŞÜK GECİKME", "YEDEKLİ VE GERİ ALINABİLİR")
        net_outer.pack(fill="x", pady=10)
        tk.Label(net, text="RSS açılır ve Ethernet adaptörünün güç tasarrufu kapatılır. Wi‑Fi adaptörüne dokunulmaz.", bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI", 9), wraplength=820, justify="left").pack(anchor="w", pady=(4, 8))
        exp_row = tk.Frame(net, bg=self.palette["PANEL_2"], highlightbackground=self.palette["BORDER"], highlightthickness=1)
        exp_row.pack(fill="x", pady=4)
        meta = tk.Frame(exp_row, bg=self.palette["PANEL_2"]); meta.pack(side="left", fill="x", expand=True, padx=12, pady=9)
        tk.Label(meta, text="Interrupt Moderation Kapalı — Deneysel", bg=self.palette["PANEL_2"], fg=self.palette["TEXT"], font=("Segoe UI Semibold", 9)).pack(anchor="w")
        tk.Label(meta, text="Paket gecikmesini azaltabilir fakat CPU kullanımını artırabilir. Varsayılan kapalıdır.", bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Segoe UI", 8), wraplength=600, justify="left").pack(anchor="w")
        AnimatedToggle(exp_row, self.network_interrupt_var, self.palette["SURFACE"], self.palette["BORDER"]).pack(side="right", padx=14)
        self._mini_action(net, "🌐 ETHERNET PROFİLİNİ UYGULA", self.start_network_apply, self.palette["ACCENT"])
        self._mini_action(net, "↶ ETHERNET AYARLARINI GERİ AL", self.start_network_restore, self.palette["RED"])
        tk.Label(net, textvariable=self.network_status_var, bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8), wraplength=820, justify="left").pack(anchor="w", pady=(4, 2))

        nv_outer, nv = self._glass_card(body, "NVIDIA OYUN BAZLI PROFİL", "GLOBAL AYAR YERİNE SEÇİLEN EXE")
        nv_outer.pack(fill="x", pady=10)
        tk.Label(nv, text="Seçilen oyuna maksimum güç, en yüksek yenileme, V-Sync/üçlü arabellek kapalı, 10 GB shader cache, yüksek performanslı doku filtreleme ve uygulama kontrollü VR kare ayarı uygular.", bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI", 9), wraplength=820, justify="left").pack(anchor="w", pady=(4, 7))
        self._mini_action(nv, "🎮 SEÇİLEN OYUNA NVIDIA PROFİLİ UYGULA", self.start_nvidia_game_profile, self.palette["GREEN"])
        tk.Label(nv, textvariable=self.nvidia_game_status_var, bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8), wraplength=820, justify="left").pack(anchor="w", pady=(4, 2))

        bios_outer, bios = self._glass_card(body, "BIOS / RE-SIZE BAR KONTROLÜ", "SADECE ANALİZ — BIOS'A YAZMAZ")
        bios_outer.pack(fill="x", pady=10)
        tk.Label(bios, text="UEFI/Legacy, Secure Boot, GPT/MBR, BIOS, anakart, GPU ve NVIDIA sistemlerde Re-Size BAR durumunu kontrol eder. Above 4G Decoding, CSM ve XMP/D.O.C.P. için öneri üretir.", bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI", 9), wraplength=820, justify="left").pack(anchor="w", pady=(4, 7))
        self._mini_action(bios, "🧠 BIOS / RE-SIZE BAR ANALİZİ YAP", self.start_bios_probe, self.palette["GOLD"])
        tk.Label(bios, textvariable=self.bios_status_var, bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8), wraplength=820, justify="left").pack(anchor="w", pady=(4, 8))

        apps_outer, apps = self._glass_card(
            body,
            "MICROSOFT UYGULAMALARINI KALDIR",
            "GERİ ALINAMAZ — STORE VE DEFENDER KORUNUR",
        )
        apps_outer.pack(fill="x", pady=10)
        tk.Label(
            apps,
            text=(
                "Mevcut Windows hesabındaki seçilmiş Microsoft tüketici "
                "uygulamalarını kaldırır. Windows kabuğu, Microsoft Store, "
                "Windows Security/Defender, Edge WebView2, App Installer, "
                "Fotoğraflar, Paint, Not Defteri ve Terminal korunur."
            ),
            bg=self.palette["PANEL"],
            fg=self.palette["TEXT"],
            font=("Segoe UI", 9),
            wraplength=820,
            justify="left",
        ).pack(anchor="w", pady=(4, 7))
        self._mini_action(
            apps,
            "🗑 MICROSOFT UYGULAMALARINI SİL",
            self.start_remove_microsoft_apps,
            self.palette["RED"],
        )
        tk.Label(
            apps,
            textvariable=self.microsoft_apps_status_var,
            bg=self.palette["PANEL"],
            fg=self.palette["RED"],
            font=("Segoe UI", 8, "bold"),
            wraplength=820,
            justify="left",
        ).pack(anchor="w", pady=(4, 8))
        return page

    def _build_v50_page(self):
        page, body = self._scroll_page(
            "PREMIUM MERKEZİ",
            "PRESENTMON • BAŞLANGIÇ • YEDEK • KURTARMA",
            "v50",
        )

        bench_outer, bench = self._glass_card(
            body,
            "ÖNCE / SONRA FPS TESTİ",
            "GERÇEK PRESENTMON CSV ÖLÇÜMÜ",
        )
        bench_outer.pack(fill="x", pady=(0, 10))
        tk.Label(
            bench,
            text="Aynı oyun, çözünürlük, grafik ayarı ve sahnede Önce/Sonra ölçümü yapar. Ortalama FPS, 1% Low, 0.1% Low, frametime ve takılma sayısını raporlar.",
            bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI", 9),
            wraplength=820, justify="left",
        ).pack(anchor="w", pady=(4, 7))
        tk.Label(bench, textvariable=self.game_exe_var, bg=self.palette["PANEL_2"], fg=self.palette["ACCENT"], font=("Segoe UI Semibold", 9), wraplength=820, justify="left", padx=10, pady=8).pack(fill="x", pady=3)
        tk.Label(bench, textvariable=self.presentmon_path_var, bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Segoe UI", 8), wraplength=820, justify="left", padx=10, pady=8).pack(fill="x", pady=3)
        duration_row = tk.Frame(bench, bg=self.palette["PANEL"]); duration_row.pack(fill="x", pady=5)
        tk.Label(duration_row, text="Test süresi:", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 9)).pack(side="left")
        ttk.Combobox(duration_row, textvariable=self.benchmark_duration_var, values=("15", "30", "45", "60", "90"), state="readonly", width=8).pack(side="left", padx=8)
        tk.Label(duration_row, text="saniye", bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 9)).pack(side="left")
        self._mini_action(bench, "🎯 OYUN EXE SEÇ", self.select_game_exe, self.palette["ACCENT"])
        self._mini_action(bench, "📟 PRESENTMON.EXE SEÇ", self.select_presentmon_exe, self.palette["ACCENT_2"])
        self._mini_action(bench, "🔴 ÖNCE TESTİNİ BAŞLAT", lambda: self.start_benchmark_capture("before"), self.palette["RED"])
        self._mini_action(bench, "🟢 BOOST + SONRA TESTİNİ BAŞLAT", lambda: self.start_benchmark_capture("after"), self.palette["GREEN"])
        self._mini_action(bench, "📊 KARŞILAŞTIRMA RAPORUNU OLUŞTUR", self.open_benchmark_report, self.palette["GOLD"])
        tk.Label(bench, textvariable=self.benchmark_status_var, bg=self.palette["PANEL"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 8, "bold"), wraplength=820, justify="left").pack(anchor="w", pady=(5, 2))
        tk.Label(bench, textvariable=self.benchmark_result_var, bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Consolas", 8), wraplength=820, justify="left").pack(anchor="w", pady=(0, 6))

        startup_outer, startup = self._glass_card(
            body,
            "BAŞLANGIÇ UYGULAMALARI ASİSTANI",
            "DOSYA SİLMEZ — YEDEKLİ KAPATIR",
        )
        startup_outer.pack(fill="x", pady=10)
        tk.Label(startup, text="Run kayıtlarını ve Başlangıç klasörlerini listeler. Sürücü, güvenlik, ses ve giriş aygıtı girdileri korumalı gösterilir. Devre dışı bırakılan girdiler yedeklenir.", bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI", 9), wraplength=820, justify="left").pack(anchor="w", pady=(4, 7))
        self._mini_action(startup, "🚦 BAŞLANGIÇ ASİSTANINI AÇ", self.open_startup_manager, self.palette["ACCENT"])
        tk.Label(startup, textvariable=self.startup_status_var, bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8)).pack(anchor="w", pady=(4, 5))

        backup_outer, backup = self._glass_card(
            body,
            "GÜVENLİ İŞLEM VE YEDEK MERKEZİ",
            "GERİ YÜKLEME NOKTASI • YEDEK DURUMU",
        )
        backup_outer.pack(fill="x", pady=10)
        tk.Label(backup, text="Windows geri yükleme noktası oluşturur; Registry, NVIDIA, Ethernet, başlangıç, FPS testi ve kaldırılan uygulama kayıtlarının durumunu tek panelde gösterir.", bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI", 9), wraplength=820, justify="left").pack(anchor="w", pady=(4, 7))
        self._mini_action(backup, "🛡 GERİ YÜKLEME NOKTASI OLUŞTUR", self.start_restore_point, self.palette["GREEN"])
        self._mini_action(backup, "🗂 YEDEK MERKEZİNİ AÇ", self.open_backup_center, self.palette["ACCENT_2"])
        tk.Label(backup, textvariable=self.backup_center_status_var, bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8), wraplength=820, justify="left").pack(anchor="w", pady=(4, 5))

        recovery_outer, recovery = self._glass_card(
            body,
            "SİLİNEN MICROSOFT UYGULAMALARINI KURTAR",
            "YEREL APPX KAYDI + STORE YEDEĞİ",
        )
        recovery_outer.pack(fill="x", pady=10)
        tk.Label(recovery, text="T-Booster ile kaldırılan Microsoft uygulamalarını listeler. Sistem dosyalarında paket kalmışsa yeniden kaydeder; bulunamazsa seçilen uygulamanın Microsoft Store aramasını açar.", bg=self.palette["PANEL"], fg=self.palette["TEXT"], font=("Segoe UI", 9), wraplength=820, justify="left").pack(anchor="w", pady=(4, 7))
        self._mini_action(recovery, "♻ UYGULAMA KURTARMA MERKEZİNİ AÇ", self.open_app_recovery, self.palette["GREEN"])
        tk.Label(recovery, textvariable=self.app_recovery_status_var, bg=self.palette["PANEL"], fg=self.palette["MUTED"], font=("Segoe UI", 8)).pack(anchor="w", pady=(4, 5))
        return page

    def _confirm_microsoft_app_removal(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Microsoft Uygulamalarını Kaldır")
        dialog.geometry("760x650")
        dialog.minsize(680, 560)
        dialog.configure(bg=self.palette["BG"])
        dialog.transient(self.root)
        dialog.grab_set()

        result = {"accepted": False}

        tk.Label(
            dialog,
            text="⚠ MICROSOFT UYGULAMALARI SİLİNECEK",
            bg=self.palette["BG"],
            fg=self.palette["RED"],
            font=("Segoe UI Black", 18),
        ).pack(anchor="w", padx=22, pady=(20, 6))
        tk.Label(
            dialog,
            text=(
                "MICROSOFT UYGULAMALARI OLARAK ŞUNLAR SİLİNECEKTİR:"
            ),
            bg=self.palette["BG"],
            fg=self.palette["TEXT"],
            font=("Segoe UI Semibold", 11),
        ).pack(anchor="w", padx=22, pady=(0, 8))

        list_frame = tk.Frame(
            dialog,
            bg=self.palette["PANEL"],
            highlightbackground=self.palette["BORDER"],
            highlightthickness=1,
        )
        list_frame.pack(fill="both", expand=True, padx=22, pady=6)
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical")
        app_list = tk.Text(
            list_frame,
            bg=self.palette["PANEL"],
            fg=self.palette["TEXT"],
            insertbackground=self.palette["TEXT"],
            font=("Segoe UI", 10),
            wrap="word",
            relief="flat",
            padx=14,
            pady=12,
            yscrollcommand=scrollbar.set,
        )
        scrollbar.configure(command=app_list.yview)
        scrollbar.pack(side="right", fill="y")
        app_list.pack(side="left", fill="both", expand=True)
        app_list.insert(
            "1.0",
            "\n".join(
                f"• {name}"
                for name in v49tools.microsoft_removable_app_labels()
            ),
        )
        app_list.configure(state="disabled")

        tk.Label(
            dialog,
            text="MICROSOFT STORE VE DEFENDER HARİÇTİR.",
            bg=self.palette["BG"],
            fg=self.palette["GREEN"],
            font=("Segoe UI Black", 11),
        ).pack(anchor="w", padx=22, pady=(10, 2))
        tk.Label(
            dialog,
            text="BU İŞLEM GERİ ALINAMAZ!",
            bg=self.palette["BG"],
            fg=self.palette["RED"],
            font=("Segoe UI Black", 15),
        ).pack(anchor="w", padx=22, pady=(0, 4))
        tk.Label(
            dialog,
            text=(
                "Yalnızca mevcut Windows hesabına uygulanır. T-Booster "
                "içinden otomatik geri alma yoktur; bazı uygulamalar daha "
                "sonra Microsoft Store üzerinden yeniden kurulabilir."
            ),
            bg=self.palette["BG"],
            fg=self.palette["MUTED"],
            font=("Segoe UI", 9),
            wraplength=700,
            justify="left",
        ).pack(anchor="w", padx=22, pady=(0, 12))

        buttons = tk.Frame(dialog, bg=self.palette["BG"])
        buttons.pack(fill="x", padx=22, pady=(0, 18))

        def cancel():
            dialog.destroy()

        def accept():
            result["accepted"] = True
            dialog.destroy()

        self.action_button(buttons, "İPTAL", cancel).pack(side="left")
        self.action_button(buttons, "DEVAM ET", accept).pack(side="right")

        dialog.protocol("WM_DELETE_WINDOW", cancel)
        dialog.wait_window()
        return bool(result["accepted"])

    def start_remove_microsoft_apps(self):
        if self.busy:
            return
        if not self._confirm_microsoft_app_removal():
            return

        confirmation = simpledialog.askstring(
            APP_NAME,
            "Son onay: Devam etmek için büyük harflerle SİL yaz:",
            parent=self.root,
        )
        if (confirmation or "").strip() != "SİL":
            self.microsoft_apps_status_var.set(
                "İşlem iptal edildi — SİL onayı verilmedi"
            )
            messagebox.showinfo(
                APP_NAME,
                "Microsoft uygulama temizliği iptal edildi.",
            )
            return

        self._set_busy(True)
        self.microsoft_apps_status_var.set(
            "Microsoft uygulamaları kontrol ediliyor ve kaldırılıyor…"
        )
        self.status_var.set("Microsoft uygulama temizliği çalışıyor…")
        threading.Thread(
            target=self._remove_microsoft_apps_worker,
            daemon=True,
        ).start()

    def _remove_microsoft_apps_worker(self):
        try:
            result = v49tools.remove_microsoft_consumer_apps(self._callback)
            self.events.put(("microsoft_apps_removed", result))
        except Exception as exc:
            self.events.put(("error_microsoft_apps", str(exc)))

    def select_presentmon_exe(self):
        path = filedialog.askopenfilename(
            title="PresentMon.exe dosyasını seç",
            filetypes=(("PresentMon uygulaması", "*.exe"), ("Tüm dosyalar", "*.*")),
        )
        if path:
            self.presentmon_path_var.set(path)
            self.benchmark_status_var.set("PresentMon seçildi: " + Path(path).name)

    def open_presentmon_official(self):
        webbrowser.open(v50tools.PRESENTMON_RELEASES_URL)
        self.benchmark_status_var.set("Resmî PresentMon GitHub sürümleri açıldı")

    def start_benchmark_capture(self, mode):
        if self.busy:
            return
        game_exe = self.game_exe_var.get().strip()
        if not Path(game_exe).is_file() or Path(game_exe).suffix.lower() != ".exe":
            messagebox.showwarning(APP_NAME, "Önce geçerli oyun EXE dosyasını seç.")
            return
        if not v50tools.process_is_running(Path(game_exe).name):
            messagebox.showwarning(
                APP_NAME,
                "Seçilen oyun işlemi şu anda çalışmıyor. Önce oyunu açıp test edeceğin sahneye gir, sonra testi başlat.",
            )
            return
        presentmon = v50tools.find_presentmon(APP_DIR, self.presentmon_path_var.get().strip())
        if presentmon is None:
            messagebox.showwarning(
                APP_NAME,
                "PresentMon.exe bulunamadı. Resmî indirme sayfasından PresentMon Console uygulamasını indirip EXE dosyasını seç.",
            )
            return
        try:
            duration = int(self.benchmark_duration_var.get())
        except ValueError:
            duration = 30
        title = "ÖNCE" if mode == "before" else "BOOST + SONRA"
        warning = (
            f"{title} testi başlatılsın mı?\n\n"
            f"• Oyun işlemi: {Path(game_exe).name}\n"
            f"• Süre: {duration} saniye\n"
            "• Başlatınca 5 saniye içinde oyuna dön\n"
            "• İki testte aynı çözünürlük, grafik ayarı ve sahneyi kullan\n"
        )
        if mode == "after":
            warning += "• Önce T-Boost ve panelde açık seçenekler uygulanacak\n"
        if not messagebox.askyesno(APP_NAME, warning):
            return
        self._set_busy(True)
        self.benchmark_status_var.set(title + " testi hazırlanıyor…")
        self.presentmon_path_var.set(str(presentmon))
        threading.Thread(
            target=self._benchmark_worker,
            args=(mode, str(presentmon), game_exe, duration),
            daemon=True,
        ).start()

    def _benchmark_worker(self, mode, presentmon, game_exe, duration):
        try:
            if mode == "after":
                self._callback("Sonra testi öncesinde T-Boost uygulanıyor…")
                core.apply_boost(self._callback, self._progress_callback)
                apply_selected_options(self._selected_option_ids(), self._callback)
            result = v50tools.capture_presentmon(
                presentmon,
                Path(game_exe).name,
                duration,
                mode,
                self._callback,
                delay_seconds=5,
            )
            self.events.put(("benchmark_done", result))
        except Exception as exc:
            self.events.put(("benchmark_error", str(exc)))

    def open_benchmark_report(self):
        try:
            result = v50tools.create_benchmark_report()
            path = result["html"]
            self.benchmark_status_var.set("Karşılaştırma raporu oluşturuldu")
            self._append_log("FPS karşılaştırma raporu: " + path)
            if os.name == "nt":
                os.startfile(path)
            else:
                webbrowser.open(Path(path).as_uri())
        except Exception as exc:
            messagebox.showwarning(APP_NAME, str(exc))

    def open_startup_manager(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("T-Booster Başlangıç Uygulamaları Asistanı")
        dialog.geometry("1120x680")
        dialog.minsize(900, 560)
        dialog.configure(bg=self.palette["BG"])
        dialog.transient(self.root)

        tk.Label(dialog, text="BAŞLANGIÇ UYGULAMALARI ASİSTANI", bg=self.palette["BG"], fg=self.palette["ACCENT"], font=("Segoe UI Black", 17)).pack(anchor="w", padx=18, pady=(16, 4))
        tk.Label(dialog, text="Seçili girdileri devre dışı bırakabilirsin. Korumalı sistem/sürücü girdileri T-Booster tarafından kapatılmaz. Dosyalar silinmez.", bg=self.palette["BG"], fg=self.palette["MUTED"], font=("Segoe UI", 9), wraplength=1060, justify="left").pack(anchor="w", padx=18, pady=(0, 10))

        holder = tk.Frame(dialog, bg=self.palette["PANEL"]); holder.pack(fill="both", expand=True, padx=18, pady=6)
        columns = ("status", "name", "scope", "kind", "impact", "publisher", "advice")
        tree = ttk.Treeview(holder, columns=columns, show="headings", selectmode="extended")
        widths = {"status":80,"name":180,"scope":130,"kind":120,"impact":85,"publisher":110,"advice":300}
        labels = {"status":"Durum","name":"Program","scope":"Kapsam","kind":"Kaynak","impact":"Etki","publisher":"Yayıncı","advice":"T-Booster Önerisi"}
        for col in columns:
            tree.heading(col, text=labels[col]); tree.column(col, width=widths[col], anchor="w")
        scroll_y = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        scroll_x = ttk.Scrollbar(holder, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        tree.grid(row=0,column=0,sticky="nsew"); scroll_y.grid(row=0,column=1,sticky="ns"); scroll_x.grid(row=1,column=0,sticky="ew")
        holder.grid_rowconfigure(0,weight=1); holder.grid_columnconfigure(0,weight=1)
        item_map = {}

        def refresh():
            tree.delete(*tree.get_children()); item_map.clear()
            try:
                entries = v50tools.list_startup_entries()
            except Exception as exc:
                messagebox.showerror(APP_NAME, "Başlangıç girdileri okunamadı:\n\n" + str(exc), parent=dialog); return
            for index, item in enumerate(entries):
                iid = "s" + str(index)
                item_map[iid] = item
                status = "Açık" if item.get("enabled") else "Kapalı"
                if item.get("protected"):
                    status += " / Korumalı"
                tree.insert("", "end", iid=iid, values=(status,item.get("name"),item.get("scope"),item.get("kind"),item.get("impact"),item.get("publisher"),item.get("recommendation")))
            self.startup_status_var.set(f"{len(entries)} başlangıç girdisi listelendi")

        def selected_ids():
            return [item_map[iid]["id"] for iid in tree.selection() if iid in item_map]

        def disable_selected():
            ids = selected_ids()
            if not ids: messagebox.showinfo(APP_NAME,"Önce bir veya daha fazla açık girdi seç.",parent=dialog); return
            if not messagebox.askyesno(APP_NAME,"Seçili başlangıç girdileri yedeklenerek devre dışı bırakılsın mı?",parent=dialog): return
            try:
                result=v50tools.disable_startup_entries(ids)
                messagebox.showinfo(APP_NAME,f"Kapatılan: {len(result['changed'])}\nAtlanan/korumalı: {len(result['skipped'])}",parent=dialog)
                refresh()
            except Exception as exc: messagebox.showerror(APP_NAME,str(exc),parent=dialog)

        def restore_selected():
            ids=selected_ids()
            if not ids: messagebox.showinfo(APP_NAME,"Geri açılacak kapalı girdileri seç.",parent=dialog); return
            try:
                result=v50tools.restore_startup_entries(ids)
                messagebox.showinfo(APP_NAME,f"Geri açılan: {len(result['changed'])}\nBaşarısız: {len(result['failed'])}",parent=dialog)
                refresh()
            except Exception as exc: messagebox.showerror(APP_NAME,str(exc),parent=dialog)

        actions=tk.Frame(dialog,bg=self.palette["BG"]); actions.pack(fill="x",padx=18,pady=(6,14))
        for label,cmd,color in (("YENİLE",refresh,self.palette["ACCENT"]),("SEÇİLİLERİ KAPAT",disable_selected,self.palette["RED"]),("SEÇİLİLERİ GERİ AÇ",restore_selected,self.palette["GREEN"]),("KAPAT",dialog.destroy,self.palette["MUTED"])):
            self.action_button(actions, label, cmd).pack(side="left",padx=(0,8))
        refresh()

    def _backup_paths(self):
        return {
            "Windows Registry / Güç": str(core.BACKUP_FILE),
            "NVIDIA Profil": str(NVIDIA_BACKUP_FILE),
            "Intel Grafik Güç Ayarı": str(INTEL_BACKUP_FILE),
            "Ethernet": str(v49tools.NETWORK_BACKUP_FILE),
            "Başlangıç Uygulamaları": str(v50tools.STARTUP_BACKUP_FILE),
            "Silinen Microsoft Uygulamaları": str(v50tools.REMOVED_APPS_LOG_FILE),
            "FPS Benchmark": str(v50tools.BENCHMARK_STATE_FILE),
        }

    def start_restore_point(self):
        if self.busy:
            return
        if not messagebox.askyesno(APP_NAME,"Windows geri yükleme noktası oluşturulsun mu? Windows aynı 24 saat içinde ikinci noktayı reddedebilir."):
            return
        self._set_busy(True); self.backup_center_status_var.set("Geri yükleme noktası oluşturuluyor…")
        threading.Thread(target=self._restore_point_worker,daemon=True).start()

    def _restore_point_worker(self):
        try: self.events.put(("restore_point_done",v50tools.create_restore_point("T-Booster Öncesi")))
        except Exception as exc: self.events.put(("restore_point_error",str(exc)))

    def _backup_status_text(self):
        rows=v50tools.backup_status(self._backup_paths())
        lines=[]
        for row in rows:
            state="HAZIR" if row["exists"] else "YOK"
            lines.append(f"[{state}] {row['label']}\n  {row['path']}\n  Güncelleme: {row['modified']} • Boyut: {row['size']} bayt")
        return "\n\n".join(lines)

    def open_backup_center(self):
        dialog=tk.Toplevel(self.root); dialog.title("T-Booster Güvenli İşlem ve Yedek Merkezi"); dialog.geometry("900x650"); dialog.configure(bg=self.palette["BG"]); dialog.transient(self.root)
        tk.Label(dialog,text="GÜVENLİ İŞLEM VE YEDEK MERKEZİ",bg=self.palette["BG"],fg=self.palette["GREEN"],font=("Segoe UI Black",17)).pack(anchor="w",padx=18,pady=(16,5))
        text_box=tk.Text(dialog,bg=self.palette["PANEL"],fg=self.palette["TEXT"],insertbackground=self.palette["TEXT"],font=("Consolas",9),wrap="word",relief="flat",padx=12,pady=10)
        text_box.pack(fill="both",expand=True,padx=18,pady=8); self.backup_text_widget=text_box
        def refresh():
            text_box.configure(state="normal"); text_box.delete("1.0","end"); text_box.insert("1.0",self._backup_status_text()); text_box.configure(state="disabled")
        def open_folder():
            v50tools.STATE_DIR.mkdir(parents=True,exist_ok=True)
            if os.name=="nt": os.startfile(str(v50tools.STATE_DIR))
        def export():
            try:
                path=v50tools.export_backup_report(self._backup_paths()); self.backup_center_status_var.set("Yedek raporu oluşturuldu: "+path)
                if os.name=="nt": os.startfile(path)
            except Exception as exc: messagebox.showerror(APP_NAME,str(exc),parent=dialog)
        def system_restore():
            try: subprocess.Popen(["rstrui.exe"],creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            except Exception as exc: messagebox.showerror(APP_NAME,str(exc),parent=dialog)
        actions=tk.Frame(dialog,bg=self.palette["BG"]); actions.pack(fill="x",padx=18,pady=(4,14))
        for label,cmd,color in (("YENİLE",refresh,self.palette["ACCENT"]),("GERİ YÜKLEME NOKTASI",self.start_restore_point,self.palette["GREEN"]),("RAPORU DIŞA AKTAR",export,self.palette["ACCENT_2"]),("YEDEK KLASÖRÜ",open_folder,self.palette["GOLD"]),("SİSTEM GERİ YÜKLEME",system_restore,self.palette["RED"]),("KAPAT",dialog.destroy,self.palette["MUTED"])):
            self.action_button(actions, label, cmd).pack(side="left",padx=(0,6))
        refresh()

    def open_app_recovery(self):
        dialog=tk.Toplevel(self.root); dialog.title("T-Booster Microsoft Uygulama Kurtarma"); dialog.geometry("940x620"); dialog.configure(bg=self.palette["BG"]); dialog.transient(self.root)
        tk.Label(dialog,text="SİLİNEN MICROSOFT UYGULAMALARINI KURTAR",bg=self.palette["BG"],fg=self.palette["GREEN"],font=("Segoe UI Black",17)).pack(anchor="w",padx=18,pady=(16,4))
        tk.Label(dialog,text="Yerel Appx paketi bulunursa yeniden kaydedilir. Bulunamazsa Microsoft Store araması açılır.",bg=self.palette["BG"],fg=self.palette["MUTED"],font=("Segoe UI",9)).pack(anchor="w",padx=18,pady=(0,10))
        holder=tk.Frame(dialog,bg=self.palette["PANEL"]); holder.pack(fill="both",expand=True,padx=18,pady=6)
        tree=ttk.Treeview(holder,columns=("label","package","date"),show="headings",selectmode="browse")
        for col,title,width in (("label","Uygulama",260),("package","Paket",380),("date","Kaldırılma",180)):
            tree.heading(col,text=title); tree.column(col,width=width,anchor="w")
        scroll=ttk.Scrollbar(holder,orient="vertical",command=tree.yview); tree.configure(yscrollcommand=scroll.set); tree.pack(side="left",fill="both",expand=True); scroll.pack(side="right",fill="y")
        self.recovery_tree=tree; self.recovery_items={}
        def refresh():
            tree.delete(*tree.get_children()); self.recovery_items={}
            items=v50tools.load_removed_apps()
            for index,item in enumerate(items):
                iid="r"+str(index); self.recovery_items[iid]=item; tree.insert("","end",iid=iid,values=(item.get("label"),item.get("name"),item.get("removed_at") or "—"))
            self.app_recovery_status_var.set(f"Kurtarılabilir uygulama kaydı: {len(items)}")
        def selected():
            sel=tree.selection(); return self.recovery_items.get(sel[0]) if sel else None
        def restore():
            item=selected()
            if not item: messagebox.showinfo(APP_NAME,"Bir uygulama seç.",parent=dialog); return
            if self.busy: return
            self._set_busy(True); self.app_recovery_status_var.set("Yeniden kurma deneniyor: "+str(item.get("label")))
            threading.Thread(target=self._app_reinstall_worker,args=(item,),daemon=True).start()
        def store():
            item=selected()
            if not item: messagebox.showinfo(APP_NAME,"Bir uygulama seç.",parent=dialog); return
            webbrowser.open(v50tools.store_search_url(str(item.get("label"))))
        actions=tk.Frame(dialog,bg=self.palette["BG"]); actions.pack(fill="x",padx=18,pady=(6,14))
        for label,cmd,color in (("YENİLE",refresh,self.palette["ACCENT"]),("YENİDEN KUR / KAYDET",restore,self.palette["GREEN"]),("MICROSOFT STORE'DA AÇ",store,self.palette["ACCENT_2"]),("KAPAT",dialog.destroy,self.palette["MUTED"])):
            self.action_button(actions, label, cmd).pack(side="left",padx=(0,8))
        refresh()

    def _app_reinstall_worker(self,item):
        try: self.events.put(("app_reinstall_done",v50tools.reinstall_removed_app(str(item.get("name")),str(item.get("label")),self._callback)))
        except Exception as exc: self.events.put(("app_reinstall_error",str(exc)))

    def select_game_exe(self):
        path = filedialog.askopenfilename(
            title="Oyun EXE dosyasını seç",
            filetypes=(("Windows uygulaması", "*.exe"), ("Tüm dosyalar", "*.*")),
        )
        if path:
            self.game_exe_var.set(path)
            self.game_status_var.set("Oyun seçildi: " + Path(path).name)

    def start_game_session(self):
        if self.game_session_active:
            messagebox.showinfo(APP_NAME, "Bir T-Booster oyun oturumu zaten çalışıyor.")
            return
        exe = self.game_exe_var.get().strip()
        if not Path(exe).is_file() or Path(exe).suffix.lower() != ".exe":
            messagebox.showwarning(APP_NAME, "Önce geçerli bir oyun EXE dosyası seç.")
            return
        warning = (
            "T-Booster oyun oturumu başlatılsın mı?\n\n"
            "• T-Booster yüksek performans güç planı etkinleşir\n"
            "• Timer 0.5 ms talep edilir; desteklenmezse 1 ms kullanılır\n"
            "• Oyun Normal Üstü veya Yüksek öncelikle açılır\n"
            "• Oyun işleminin güç kısıtlaması kapatılır\n"
            "• Oyun kapanınca önceki güç planı ve timer geri döner"
        )
        if not messagebox.askyesno(APP_NAME, warning):
            return
        self.game_session_active = True
        self.game_status_var.set("Oyun oturumu hazırlanıyor…")
        threading.Thread(target=self._game_session_worker, args=(exe,), daemon=True).start()

    def _game_session_worker(self, exe):
        try:
            previous = v49tools.active_power_plan_guid()
            core.apply_power_plan(core.BackupStore(), self._callback)
            priority = "high" if self.game_priority_var.get() == "Yüksek" else "above_normal"
            self.events.put(("game_started", Path(exe).name))
            result = v49tools.run_game_session(exe, priority, self._callback, previous)
            self.events.put(("game_finished", result))
        except Exception as exc:
            v49tools.stop_active_session()
            self.events.put(("error_game", str(exc)))

    def start_network_apply(self):
        if self.busy: return
        if not messagebox.askyesno(APP_NAME, "Etkin fiziksel Ethernet adaptöründe RSS ve güç yönetimi ayarları yedeklenip performans profili uygulansın mı? Ağ bağlantısı kısa süre kesilebilir."):
            return
        self._set_busy(True)
        threading.Thread(target=self._network_apply_worker, daemon=True).start()

    def _network_apply_worker(self):
        try:
            result = v49tools.apply_ethernet_low_latency(bool(self.network_interrupt_var.get()), self._callback)
            self.events.put(("network_done", result))
        except Exception as exc:
            self.events.put(("error", "Ethernet profili uygulanamadı:\n" + str(exc)))

    def start_network_restore(self):
        if self.busy: return
        if not v49tools.ethernet_backup_exists():
            messagebox.showinfo(APP_NAME, "Geri alınacak Ethernet yedeği bulunamadı.")
            return
        if not messagebox.askyesno(APP_NAME, "Ethernet adaptörü yedeklenen ayarlarına döndürülsün mü? Ağ bağlantısı kısa süre kesilebilir."):
            return
        self._set_busy(True)
        threading.Thread(target=self._network_restore_worker, daemon=True).start()

    def _network_restore_worker(self):
        try:
            self.events.put(("network_restored", v49tools.restore_ethernet(self._callback)))
        except Exception as exc:
            self.events.put(("error", "Ethernet geri alınamadı:\n" + str(exc)))

    def start_nvidia_game_profile(self):
        if self.busy: return
        exe_path = self.game_exe_var.get().strip()
        if not Path(exe_path).is_file() or Path(exe_path).suffix.lower() != ".exe":
            messagebox.showwarning(APP_NAME, "Önce Oyun EXE Seç düğmesiyle oyun dosyasını seç.")
            return
        detected = self.driver_data if self.driver_data.get("ok") else driver_hardware_info()
        if "nvidia" not in (detected.get("gpu_vendors") or []):
            messagebox.showwarning(APP_NAME, "Bu sistemde NVIDIA ekran kartı algılanmadı.")
            return
        if not messagebox.askyesno(APP_NAME, "Seçilen oyuna özel NVIDIA performans profili uygulansın mı? Mevcut özelleştirilmiş NVIDIA profilleri önce yedeklenir."):
            return
        self._set_busy(True)
        threading.Thread(target=self._nvidia_game_profile_worker, args=(exe_path,), daemon=True).start()

    def _nvidia_game_profile_worker(self, exe_path):
        try:
            exe = ensure_nvidia_profile_inspector(self._callback, allow_download=True)
            state = _load_nvidia_state()
            if not state.get("active") or not NVIDIA_BACKUP_FILE.exists():
                _export_nvidia_backup(exe, self._callback)
            result = v49tools.import_nvidia_game_profile(str(exe), exe_path, self._callback)
            state.update({
                "active": True,
                "backup": str(NVIDIA_BACKUP_FILE),
                "game_profile": result,
                "applied_at": dt.datetime.now().isoformat(timespec="seconds"),
            })
            _save_nvidia_state(state)
            self.events.put(("nvidia_game_done", result))
        except Exception as exc:
            core.log_line(traceback.format_exc())
            self.events.put(("error", "NVIDIA oyun profili uygulanamadı:\n" + str(exc)))

    def start_bios_probe(self):
        if self.busy: return
        self._set_busy(True)
        self.bios_status_var.set("BIOS ve Re-Size BAR bilgileri okunuyor…")
        threading.Thread(target=self._bios_probe_worker, daemon=True).start()

    def _bios_probe_worker(self):
        try:
            self.events.put(("bios_done", v49tools.bios_rebar_probe()))
        except Exception as exc:
            self.events.put(("error", "BIOS analizi tamamlanamadı:\n" + str(exc)))

    def _select_recommended_200_tweaks(self):
        count = 0
        for tweak in TB_200_TWEAKS:
            value = (
                bool(tweak.get("recommended"))
                and tweak["key"] not in TB_PROTECTED_COMMUNICATION_KEYS
            )
            variable = self.option_vars.get(tweak["key"])
            if variable is not None:
                variable.set(value)
                count += int(value)
        self.status_var.set(f"200 Tweak Paketi: {count} önerilen seçenek işaretlendi")

    def _clear_200_tweaks(self):
        for tweak in TB_200_TWEAKS:
            variable = self.option_vars.get(tweak["key"])
            if variable is not None:
                variable.set(False)
        self.status_var.set("200 Tweak Paketi seçimleri temizlendi")

    def _build_tweak100_page(self):
        page, body = self._scroll_page(
            "T-BOOSTER 200 TWEAK PAKETİ",
            "200 BENZERSİZ SEÇENEK • MANUEL KONTROL",
            "tweak100",
        )
        intro_outer, intro = self._glass_card(
            body,
            "200 TWEAK KONTROL MERKEZİ",
            "FPS + ARKA PLAN + EXPLORER + GİZLİLİK + SİSTEM",
        )
        intro_outer.pack(fill="x", pady=(0, 10))
        tk.Label(
            intro,
            text=(
                "Bu sayfada tam 200 benzersiz seçenek bulunur. Bazı temel seçenekler diğer T-Booster panelleriyle "
                "senkronize olduğu için mevcut durumunu gösterebilir. Hepsi FPS artırmaz; bazıları "
                "arka plan yükünü, Explorer davranışını, güncelleme ayarlarını veya gizliliği düzenler. "
                "Mikrofon, kamera ve genel bildirimleri bozabilecek eski seçenekler listeden çıkarılmıştır."
            ),
            bg=self.palette["PANEL"],
            fg=self.palette["TEXT"],
            font=("Segoe UI", 9),
            wraplength=820,
            justify="left",
        ).pack(anchor="w", pady=(4, 8))
        self._mini_action(intro, "✓ T-BOOSTER ÖNERİLEN GÜVENLİLERİ SEÇ", self._select_recommended_200_tweaks, self.palette["GREEN"])
        self._mini_action(intro, "✕ 200 TWEAK SEÇİMLERİNİ TEMİZLE", self._clear_200_tweaks, self.palette["MUTED"])
        self._mini_action(intro, "⚡ SEÇİLİ 200 TWEAK AYARLARINI UYGULA", self.start_apply_selected, self.palette["GOLD"])

        visible_tweaks = [
            tweak
            for tweak in TB_200_TWEAKS
            if tweak["key"] not in TB_PROTECTED_COMMUNICATION_KEYS
        ]
        categories = []
        for tweak in visible_tweaks:
            if tweak["category"] not in categories:
                categories.append(tweak["category"])
        for category in categories:
            items = [
                t for t in visible_tweaks if t["category"] == category
            ]
            outer, card = self._glass_card(body, category.upper(), f"{len(items)} SEÇENEK")
            outer.pack(fill="x", pady=10)
            for tweak in items:
                accent = self.palette.get(tweak.get("accent", "ACCENT"), self.palette["ACCENT"])
                self._toggle_row(
                    card,
                    tweak["title"],
                    tweak["description"],
                    tweak["key"],
                    accent,
                )
        self._mini_action(body, "⚡ SEÇİLİ 200 TWEAK AYARLARINI UYGULA", self.start_apply_selected, self.palette["GOLD"])
        return page

    def _build_xmp_page(self):
        page, body = self._scroll_page("D.O.C.P. / XMP ASİSTANI", "BIOS REHBERİ — OTOMATİK AÇMA YOK", "xmp")
        warning = tk.Frame(body,bg=self.palette["GLASS"],highlightbackground=self.palette["GOLD"],highlightthickness=1); warning.pack(fill="x",pady=(0,12))
        tk.Label(warning,text="⚠ XMP / D.O.C.P. WINDOWS'TAN ZORLA AÇILMAZ",bg=self.palette["GLASS"],fg=self.palette["GOLD"],font=("Segoe UI Semibold",10,"bold")).pack(anchor="w",padx=14,pady=(11,3))
        tk.Label(warning,text="Bu asistan RAM'i analiz eder ve BIOS'a geçiş sağlar. Frekans veya voltajı otomatik değiştirmez.",bg=self.palette["GLASS"],fg=self.palette["MUTED"],font=("Segoe UI",9),wraplength=840,justify="left").pack(anchor="w",padx=14,pady=(0,11))
        info_outer, info = self._glass_card(body,"RAM VE ANAKART ANALİZİ","CANLI CIM BİLGİSİ"); info_outer.pack(fill="x",pady=8)
        for variable,color in ((self.xmp_vars["board"],self.palette["ACCENT"]),(self.xmp_vars["bios"],self.palette["ACCENT_2"]),(self.xmp_vars["summary"],self.palette["GREEN"])):
            row=tk.Frame(info,bg=self.palette["PANEL_2"],highlightbackground=self.palette["BORDER"],highlightthickness=1); row.pack(fill="x",pady=4); tk.Label(row,textvariable=variable,bg=self.palette["PANEL_2"],fg=color,font=("Segoe UI Semibold",9),wraplength=820,justify="left").pack(anchor="w",padx=12,pady=9)
        profile_color = "GOLD"
        if self.xmp_data:
            profile_color = "GREEN" if self.xmp_data.get("ok") and not self.xmp_data.get("mixed") else "RED"
        self.xmp_warning_label=tk.Label(info,textvariable=self.xmp_vars["profile"],bg=self.palette["GLASS"],fg=self.palette[profile_color],font=("Segoe UI Semibold",9,"bold"),wraplength=820,justify="left",padx=12,pady=11); self.xmp_warning_label.pack(fill="x",pady=(8,2))
        modules_outer, modules = self._glass_card(body,"TAKILI RAM MODÜLLERİ","PARÇA KODU / HIZ"); modules_outer.pack(fill="x",pady=8)
        tk.Label(modules,textvariable=self.xmp_vars["modules"],bg=self.palette["PANEL"],fg=self.palette["TEXT"],font=("Consolas",9),wraplength=840,justify="left").pack(anchor="w",fill="x",pady=6)
        guide_outer, guide = self._glass_card(body,"BIOS ADIMLARI","ASUS / GENEL"); guide_outer.pack(fill="x",pady=8)
        guide_text="1. BIOS/UEFI'ye yeniden başlat.\n2. ASUS: AI Tweaker → AI Overclock Tuner → D.O.C.P.\n3. Diğer markalarda XMP, A-XMP veya EXPO bölümünü aç.\n4. Karışık RAM varsa doğrudan 3600 yerine 3000–3200 MHz ile başla.\n5. DRAM voltajını RAM etiketindeki değerde tut.\n6. Kaydet ve uzun stabilite testi yap."
        tk.Label(guide,text=guide_text,bg=self.palette["PANEL"],fg=self.palette["TEXT"],font=("Segoe UI",9),wraplength=840,justify="left").pack(anchor="w",pady=6)
        actions=tk.Frame(body,bg=self.palette["PANEL"]); actions.pack(fill="x",pady=(10,4))
        self._mini_action(actions,"↻ RAM BİLGİSİNİ YENİLE",self._start_xmp_probe,self.palette["ACCENT"])
        self._mini_action(actions,"⚙ UEFI / BIOS'A YENİDEN BAŞLAT",self.restart_to_uefi,self.palette["GOLD"])
        self._mini_action(actions,"🛠 GELİŞMİŞ BAŞLANGIÇ MENÜSÜ",self.restart_to_advanced_startup,self.palette["ACCENT_2"])
        return page

    def restart_to_uefi(self):
        if not messagebox.askyesno(APP_NAME,"Bilgisayar UEFI/BIOS ekranına yeniden başlatılsın mı?\n\nAçık belgelerini önce kaydet."): return
        result=core.run_command(["shutdown.exe","/r","/fw","/t","0"],timeout=10)
        if getattr(result,"returncode",1)!=0:
            messagebox.showwarning(APP_NAME,"Doğrudan UEFI komutu kabul edilmedi. Gelişmiş Başlangıç açılacak.")
            core.run_command(["shutdown.exe","/r","/o","/t","0"],timeout=10)

    def restart_to_advanced_startup(self):
        if not messagebox.askyesno(APP_NAME,"Bilgisayar Gelişmiş Başlangıç menüsüne yeniden başlatılsın mı?\n\nAçık belgelerini önce kaydet."): return
        core.run_command(["shutdown.exe","/r","/o","/t","0"],timeout=10)

    def _build_restore_page(self):
        page = self._page(); outer, body = self._glass_card(page, "TÜM AYARLARI GERİ AL", "KURTARMA MERKEZİ"); outer.pack(fill="both", expand=True)
        panel = tk.Frame(body, bg=self.palette["PANEL_2"], highlightbackground=self.palette["RED"], highlightthickness=1); panel.pack(fill="x", pady=(10, 16)); tk.Label(panel, text="↶", bg=self.palette["PANEL_2"], fg=self.palette["RED"], font=("Segoe UI", 42, "bold")).pack(pady=(20, 4)); tk.Label(panel, text="T-BOOSTER DEĞİŞİKLİKLERİNİ GERİ AL", bg=self.palette["PANEL_2"], fg=self.palette["TEXT"], font=("Segoe UI Black", 18)).pack(); tk.Label(panel, text="Registry, ilk güç planı, MSI Mode, BCD zamanlayıcıları ve görsel efekt yedeğini geri yükler.", bg=self.palette["PANEL_2"], fg=self.palette["MUTED"], font=("Segoe UI", 10), wraplength=760, justify="center").pack(pady=(8, 16)); self.action_button(panel, "ŞİMDİ TÜM AYARLARI GERİ AL", self.start_restore).pack(pady=(0, 22))
        note = tk.Frame(body, bg=self.palette["GLASS"], highlightbackground=self.palette["BORDER"], highlightthickness=1); note.pack(fill="x"); tk.Label(note, text="ÖNEMLİ", bg=self.palette["GLASS"], fg=self.palette["GOLD"], font=("Segoe UI Semibold", 9, "bold")).pack(anchor="w", padx=12, pady=(10, 2)); tk.Label(note, text="Xbox Appx paketleri kaldırıldıysa Geri Al bunları yeniden kurmaz. Diğer yedeklenen ayarlar ilk hâline döner.", bg=self.palette["GLASS"], fg=self.palette["MUTED"], font=("Segoe UI", 9), wraplength=820, justify="left").pack(anchor="w", padx=12, pady=(0, 10)); return page

    def _build_logs_page(self):
        page = self._page()
        outer, body = self._glass_card(page, "İŞLEM GÜNLÜĞÜ", "CANLI")
        outer.pack(fill="both", expand=True)
        toolbar = tk.Frame(body, bg=self.palette["PANEL"])
        toolbar.pack(fill="x", pady=(0, 8))
        tk.Label(toolbar, text="Günlükte ara", bg=self.palette["PANEL"], fg=self.palette["TEXT"],
                 font=("Segoe UI Semibold", 9)).pack(side="left", padx=(0, 8))
        search = tk.Entry(toolbar, textvariable=self.log_query, bg=self.palette["SURFACE"],
                          fg=self.palette["TEXT"], insertbackground=self.palette["TEXT"],
                          font=("Segoe UI", 10), relief="flat")
        search.pack(side="left", fill="x", expand=True, ipady=5)
        search.bind("<Escape>", lambda _event: self.log_query.set(""))
        self.action_button(toolbar, "Günlüğü dışa aktar", self.release_ui.export_log).pack(side="right", padx=(8, 0))
        log_frame = tk.Frame(body, bg=self.palette["PANEL"])
        log_frame.pack(fill="both", expand=True)
        self.log_box = tk.Text(log_frame, bg=self.palette["SURFACE"], fg=self.palette["TEXT"],
                               insertbackground=self.palette["TEXT"], relief="flat", font=("Consolas", 9),
                               padx=12, pady=10, state="disabled", wrap="word")
        scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y", padx=(4, 0))
        self.log_box.pack(side="left", fill="both", expand=True)
        if not self.log_history:
            self._append_log("T-BOOSTER hazır.")
        else:
            self._render_logs()
        return page

    def _render_logs(self, *_args, follow=False):
        box = getattr(self, "log_box", None)
        if box is None or not box.winfo_exists():
            return
        query = self.release_ui._search_key(self.log_query.get().strip())
        matches = [line for line in self.log_history if query in self.release_ui._search_key(line)]
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", "\n".join(matches) if matches else "Eşleşen kayıt bulunamadı.")
        if follow and not query:
            box.see("end")
        box.configure(state="disabled")

    def _append_log(self, text):
        line = f"[{dt.datetime.now().strftime('%H:%M:%S')}] {text}"
        self.log_history.append(line)
        self.log_history = self.log_history[-300:]
        self._render_logs(follow=True)

    def _start_hardware_probe(self): threading.Thread(target=self._hardware_worker, daemon=True).start()
    def _hardware_worker(self):
        try:
            base = _complete_hardware_fallback(core.hardware_info())
            self.events.put(("hardware", base))
            enriched = rich_system_info(base)
            self.events.put(("hardware", enriched))
        except Exception as exc:
            core.log_line(f"Donanım özeti hatası: {exc}")
            self.events.put(("hardware", _complete_hardware_fallback()))
            self.events.put(("hardware_error", str(exc)))

    def _start_driver_probe(self):
        if self.driver_busy:
            return
        self.driver_busy = True
        self.driver_vars["status"].set("Ekran kartı ve anakart algılanıyor…")
        threading.Thread(target=self._driver_worker, daemon=True).start()

    def _driver_worker(self):
        try:
            self.events.put(("drivers", driver_hardware_info()))
        except Exception as exc:
            self.events.put(("drivers", {"ok": False, "error": str(exc)}))
        finally:
            self.driver_busy = False

    def _start_xmp_probe(self):
        if self.xmp_busy: return
        self.xmp_busy=True; self.xmp_vars["status"].set("RAM profili yenileniyor…"); threading.Thread(target=self._xmp_worker,daemon=True).start()
    def _xmp_worker(self):
        try: self.events.put(("xmp",memory_profile_info()))
        except Exception as exc: self.events.put(("xmp",{"ok":False,"error":str(exc)}))
        finally: self.xmp_busy=False

    def _schedule_metrics_probe(self):
        if not self.metrics_busy:
            self.metrics_busy = True; threading.Thread(target=self._metrics_worker, daemon=True).start()
        self.root.after(1200, self._schedule_metrics_probe)
    def _metrics_worker(self):
        try: self.events.put(("metrics", collect_metrics()))
        except Exception as exc: core.log_line(f"V4 metrik hatası: {exc}")
        finally: self.metrics_busy = False

    def _animate_metric_bars(self):
        for key, target in self.metric_targets.items():
            current = self.metric_values.get(key, 0.0)
            current = target if self.root.reduced_motion else current + (target - current) * 0.18
            if abs(target-current) < 0.15: current = target
            self.metric_values[key] = current
            progress = self.metric_progress.get(key)
            if progress is not None and progress.winfo_exists(): progress.value = max(0, min(100, current))
        self.root.after(40, self._animate_metric_bars)

    def _selected_option_ids(self):
        return [
            key
            for key, variable in self.option_vars.items()
            if variable.get()
            and key not in TB_PROTECTED_COMMUNICATION_KEYS
        ]
    def apply_ultra_preset(self):
        excluded = {
            "lock_screen_off", "numlock_on",
            "sticky_keys_off", "aero_shake_off", "end_task_menu",
            "tray_icons_always", "full_path_title", "device_metadata_off",
            "fast_startup_off", "driver_updates_off", "store_auto_updates_off",
            "ntfs_memoryusage_2", "windows_spotlight_off", "t100_lock_slideshow_off",
            *TB_PROTECTED_COMMUNICATION_KEYS,
        }
        for key in self.option_vars:
            self.option_vars[key].set(key not in excluded)
        for key in ULTRA_V53_OPTION_KEYS:
            variable = self.option_vars.get(key)
            if variable is not None:
                variable.set(True)
        selected = sum(1 for variable in self.option_vars.values() if variable.get())
        self.status_var.set(f"Ultra MAX hazır: {selected} modül/seçenek işaretlendi")

    def _set_busy(self, value): self.busy = value; self.root.configure(cursor="watch" if value else "")
    def _callback(self, text): self.events.put(("log", text))
    def _progress_callback(self, current, total): self.events.put(("progress", int(current / max(total, 1) * 100)))

    def _find_amd_software(self):
        candidates = [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "AMD" / "CNext" / "CNext" / "RadeonSoftware.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "AMD" / "CNext" / "CNext" / "AMDRSServ.exe",
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return None

    def _copy_amd_performance_checklist(self):
        checklist = (
            "T-BOOSTER AMD MAKSİMUM PERFORMANS KONTROL LİSTESİ\n"
            "Gaming > Graphics > Global Graphics\n"
            "• Graphics Profile: Custom veya Performance/HYPR-RX (destekleniyorsa)\n"
            "• Radeon Chill: Kapalı\n"
            "• Wait for Vertical Refresh: Always Off\n"
            "• Enhanced Sync: Kapalı (G-SYNC/V-Syncsiz kullanım)\n"
            "• Frame Rate Target Control: Kapalı\n"
            "• Anti-Aliasing: Uygulama ayarlarını kullan\n"
            "• Morphological Anti-Aliasing: Kapalı\n"
            "• Anisotropic Filtering: Uygulama ayarlarını kullan\n"
            "• Texture Filtering Quality: Performance\n"
            "• Surface Format Optimization: Açık\n"
            "• OpenGL Triple Buffering: Kapalı\n"
        )
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(checklist)
            self.root.update()
        except Exception as exc:
            core.log_line(f"AMD ayar listesi panoya kopyalanamadı: {exc}")

    def start_amd_performance(self):
        if self.busy:
            return

        detected = (
            self.driver_data
            if self.driver_data.get("ok")
            else driver_hardware_info()
        )
        if not detected.get("ok") or "amd" not in (
            detected.get("gpu_vendors") or []
        ):
            messagebox.showwarning(
                APP_NAME,
                "Bu sistemde AMD Radeon ekran kartı algılanmadı.",
            )
            return

        warning = (
            "AMD MAKSİMUM PERFORMANS ön ayarı uygulansın mı?\n\n"
            "Otomatik uygulanacaklar:\n"
            "• T-Booster güvenli Windows/GPU güç performans ayarları\n"
            "• Game Mode açık, Game DVR kapalı\n"
            "• HAGS ve Power Throttling performans ayarları\n"
            "• MMCSS oyun önceliği\n\n"
            "Ardından AMD Software açılır ve sürücü içi performans "
            "ayar listesi panoya kopyalanır.\n\n"
            "AMD kartında test edilmemiş Registry anahtarı veya otomatik "
            "overclock uygulanmaz."
        )
        if not messagebox.askyesno(APP_NAME, warning):
            return

        self._set_busy(True)
        self.main_progress.value = 10
        self.status_var.set(
            "AMD güvenli performans ayarları hazırlanıyor…"
        )
        threading.Thread(
            target=self._amd_performance_worker,
            daemon=True,
        ).start()

    def _amd_performance_worker(self):
        try:
            result = core.apply_boost(
                self._callback,
                self._progress_callback,
            )
            result["extras"] = apply_selected_options(
                [
                    "game_mode",
                    "game_dvr_off",
                    "hags",
                    "power_throttle_off",
                    "fullscreen_opt_off",
                    "ultra_mmcss_safe",
                ],
                self._callback,
            )

            amd_software = self._find_amd_software()
            opened = False
            if amd_software is not None:
                try:
                    os.startfile(str(amd_software))
                    opened = True
                except Exception as exc:
                    core.log_line(
                        f"AMD Software açılamadı: {exc}"
                    )

            result["amd_software_opened"] = opened
            result["gpu_names"] = (
                self.driver_data.get("gpu_names") or ["AMD Radeon GPU"]
            )
            self.events.put(("done_amd", result))
        except Exception as exc:
            core.log_line(traceback.format_exc())
            self.events.put(
                (
                    "error",
                    "AMD maksimum performans ön ayarı uygulanamadı:\n"
                    + str(exc),
                )
            )

    def start_intel_performance(self):
        if self.busy:
            return

        detected = (
            self.driver_data
            if self.driver_data.get("ok")
            else driver_hardware_info()
        )
        if not detected.get("ok") or "intel" not in (
            detected.get("gpu_vendors") or []
        ):
            messagebox.showwarning(
                APP_NAME,
                "Bu sistemde Intel ekran kartı algılanmadı.",
            )
            return

        warning = (
            "INTEL MAKSİMUM PERFORMANS ön ayarı uygulansın mı?\n\n"
            "Otomatik uygulanacaklar:\n"
            "• Intel Graphics Power Plan: Prize takılı kullanımda Maximum Performance\n"
            "• Batarya Intel grafik profili korunur\n"
            "• Game Mode açık, Game DVR kapalı\n"
            "• HAGS ve Power Throttling performans ayarları\n"
            "• MMCSS oyun önceliği\n\n"
            "Önce Intel grafik güç değeri yedeklenir. TÜM AYARLARI GERİ AL "
            "düğmesi eski değeri geri yükler.\n\n"
            "Intel sürücüsünde sunulmayan/deneysel Registry anahtarı, voltaj "
            "veya overclock uygulanmaz."
        )
        if not messagebox.askyesno(APP_NAME, warning):
            return

        self._set_busy(True)
        self.main_progress.value = 10
        self.status_var.set("Intel güvenli performans ayarları hazırlanıyor…")
        threading.Thread(
            target=self._intel_performance_worker,
            daemon=True,
        ).start()

    def _intel_performance_worker(self):
        try:
            result = core.apply_boost(
                self._callback,
                self._progress_callback,
            )
            result["extras"] = apply_selected_options(
                [
                    "game_mode",
                    "game_dvr_off",
                    "hags",
                    "power_throttle_off",
                    "fullscreen_opt_off",
                    "ultra_mmcss_safe",
                ],
                self._callback,
            )
            result["intel"] = apply_intel_max_performance(self._callback)
            result["gpu_names"] = (
                self.driver_data.get("gpu_names")
                or result["intel"].get("gpu_names")
                or ["Intel GPU"]
            )
            self.events.put(("done_intel", result))
        except Exception as exc:
            core.log_line(traceback.format_exc())
            self.events.put(
                (
                    "error",
                    "Intel maksimum performans ön ayarı uygulanamadı:\n"
                    + str(exc),
                )
            )

    def start_nvidia_performance(self):
        if self.busy:
            return

        detected = self.driver_data if self.driver_data.get("ok") else driver_hardware_info()
        if not detected.get("ok") or "nvidia" not in (detected.get("gpu_vendors") or []):
            messagebox.showwarning(APP_NAME, "Bu sistemde NVIDIA ekran kartı algılanmadı.")
            return

        tool_missing = find_nvidia_profile_inspector() is None
        warning = (
            "NVIDIA MAKSİMUM PERFORMANS profili uygulansın mı?\n\n"
            "Uygulanacaklar:\n"
            "• Güç yönetimi: Maksimum performansı tercih et\n"
            "• Tercih edilen yenileme: Kullanılabilecek en yüksek\n"
            "• V-Sync: Zorla kapalı\n"
            "• G-SYNC / VRR global profil ayarları: Kapalı\n"
            "• Üçlü arabelleğe alma: Kapalı\n\n"
            "Önce mevcut NVIDIA profil özelleştirmeleri yedeklenir. "
            "TÜM AYARLARI GERİ AL düğmesi bu yedeği geri yükler."
        )
        if tool_missing:
            warning += (
                "\n\nNVIDIA Profile Inspector bilgisayarda bulunamadı. "
                "Devam edersen yalnızca resmî GitHub deposunun son sürümü indirilir."
            )

        if not messagebox.askyesno(APP_NAME, warning):
            return

        self._set_busy(True)
        self.main_progress.value = 15
        self.status_var.set("NVIDIA profil yedeği ve performans ayarları hazırlanıyor…")
        threading.Thread(target=self._nvidia_performance_worker, daemon=True).start()

    def _nvidia_performance_worker(self):
        try:
            result = apply_nvidia_max_performance(self._callback, allow_download=True)
            self.events.put(("done_nvidia", result))
        except Exception as exc:
            core.log_line(traceback.format_exc())
            self.events.put(("error", f"NVIDIA maksimum performans profili uygulanamadı:\n{exc}"))

    def _capture_wallpaper_state(self):
        state = {
            "path": "",
            "style": None,
            "tile": None,
            "slideshow": None,
        }
        try:
            buffer = ctypes.create_unicode_buffer(32768)
            ok = ctypes.windll.user32.SystemParametersInfoW(
                0x0073,
                len(buffer),
                buffer,
                0,
            )
            if ok:
                state["path"] = buffer.value
        except Exception as exc:
            core.log_line(f"Duvar kağıdı yolu okunamadı: {exc}")

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Control Panel\Desktop",
                0,
                winreg.KEY_READ,
            ) as key:
                for name, field in (("Wallpaper", "path"), ("WallpaperStyle", "style"), ("TileWallpaper", "tile")):
                    try:
                        value, _kind = winreg.QueryValueEx(key, name)
                        if name != "Wallpaper" or not state["path"]:
                            state[field] = str(value)
                    except OSError:
                        pass
        except Exception as exc:
            core.log_line(f"Duvar kağıdı Registry bilgisi okunamadı: {exc}")

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\Wallpapers",
                0,
                winreg.KEY_READ,
            ) as key:
                value, _kind = winreg.QueryValueEx(key, "BackgroundType")
                state["slideshow"] = int(value)
        except Exception:
            pass
        return state

    def _restore_wallpaper_state(self, state):
        if not isinstance(state, dict):
            return False
        path = str(state.get("path") or "").strip()
        if not path:
            fallback = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Themes" / "TranscodedWallpaper"
            if fallback.is_file():
                path = str(fallback)
                state["path"] = path
        try:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                r"Control Panel\Desktop",
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                if path:
                    winreg.SetValueEx(key, "Wallpaper", 0, winreg.REG_SZ, path)
                if state.get("style") is not None:
                    winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, str(state["style"]))
                if state.get("tile") is not None:
                    winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, str(state["tile"]))
        except Exception as exc:
            core.log_line(f"Duvar kağıdı Registry bilgisi geri yüklenemedi: {exc}")

        restored = False
        if path:
            try:
                restored = bool(
                    ctypes.windll.user32.SystemParametersInfoW(
                        0x0014,
                        0,
                        path,
                        0x0001 | 0x0002,
                    )
                )
            except Exception as exc:
                core.log_line(f"Duvar kağıdı yeniden uygulanamadı: {exc}")
        try:
            core.run_command(
                ["rundll32.exe", "user32.dll,UpdatePerUserSystemParameters"],
                timeout=20,
            )
        except Exception:
            pass
        return restored or not path

    def start_repair_wallpaper(self):
        if self.busy:
            return
        state = self._capture_wallpaper_state()
        path = str(state.get("path") or "").strip()
        if not path:
            messagebox.showinfo(
                APP_NAME,
                "Windows'ta kayıtlı bir duvar kağıdı yolu bulunamadı. Windows Ayarları > Kişiselleştirme > Arka Plan bölümünden bir görsel seçebilirsin.",
            )
            return
        ok = self._restore_wallpaper_state(state)
        if ok:
            self.status_var.set("Duvar kağıdı yeniden uygulandı ve korumaya alındı")
            self._append_log("Duvar kağıdı yeniden uygulandı: " + path)
            messagebox.showinfo(APP_NAME, "Duvar kağıdı yeniden uygulandı. Ultra Boost artık bu ayara dokunmayacak.")
        else:
            messagebox.showerror(APP_NAME, "Duvar kağıdı yeniden uygulanamadı. Dosyanın hâlâ mevcut olduğunu kontrol et.")

    def start_real_fps_mode(self):
        if self.busy:
            return
        warning = (
            "GERÇEK FPS MODU uygulansın mı?\n\n"
            "Uygulanacak güvenli adımlar:\n"
            "• Game Mode açık, Game DVR kapalı\n"
            "• Yüksek performanslı güç / CPU / depolama politikaları\n"
            "• Desteklenen GPU için MSI Mode\n"
            "• SSD TRIM ve NVMe/AHCI performansı\n"
            "• Seçilen veya otomatik bulunan oyuna yüksek GPU tercihi\n"
            "• Intel grafik güç profili (varsa)\n"
            "• Ethernet düşük gecikme profili\n"
            "• Hz, XMP/RAM, disk ve sürücü kontrolü\n\n"
            "HAGS, MPO, tam ekran optimizasyonu, overclock, voltaj, VBS ve "
            "sayfa dosyası gibi sisteme göre değişen ayarlar zorlanmaz.\n\n"
            "Devam edilsin mi?"
        )
        if not messagebox.askyesno(APP_NAME, warning):
            return
        self._set_busy(True)
        self.main_progress.value = 0
        self.status_var.set("Gerçek FPS Modu uygulanıyor…")
        self.verify_var.set("Güvenli performans katmanı hazırlanıyor…")
        threading.Thread(target=self._real_fps_worker, daemon=True).start()

    def _real_fps_worker(self):
        wallpaper_state = self._capture_wallpaper_state()
        try:
            repair_communication_features(self._callback)
            repair_alt_tab_display(self._callback)
            result = apply_real_fps_performance_bundle(
                self.game_exe_var.get().strip(),
                self._callback,
                self._progress_callback,
            )
            result["wallpaper_protected"] = self._restore_wallpaper_state(wallpaper_state)
            self.events.put(("done_real_fps", result))
        except Exception as exc:
            try:
                self._restore_wallpaper_state(wallpaper_state)
            except Exception:
                pass
            core.log_line(traceback.format_exc())
            self.events.put(("error", "Gerçek FPS Modu tamamlanamadı:\n" + str(exc)))

    def start_boost(self, mode="smart"):
        if self.busy:
            return

        self.boost_mode = mode

        if mode == "ultra":
            self.apply_ultra_preset()
            selected_count = sum(1 for variable in self.option_vars.values() if variable.get())
            warning = (
                f"ULTRA BOOST MAX uygulansın mı?\n\n"
                f"İşaretlenen modül/seçenek: {selected_count}\n"
                "Ek gelişmiş katman: 30+ donanım-uyumlu kontrol ve uygulama\n\n"
                "Yeni Ultra MAX adımları:\n"
                "• CPU latency hint performansı / EPP / çekirdek unpark\n"
                "• Daha hızlı performans yükseltme ve kademeli düşürme politikası\n"
                "• NVMe geçiş toleransı 0 ms ve AC idle gecikmesi\n"
                "• SATA AHCI link güç yönetimi Active\n"
                "• Aygıt idle politikası Performance\n"
                "• Seçilen oyun için Windows Yüksek Performanslı GPU tercihi\n"
                "• Oyun çalışıyorsa oturumluk Yüksek işlem önceliği\n"
                "• Ethernet varsa RSS açık + güç tasarrufu kapalı (yedekli)\n"
                "• MMCSS Games: GPU Priority 8 / Priority 6 / High\n"
                "• SystemResponsiveness: 10\n"
                "• Game DVR/Xbox arka plan yükü azaltma\n"
                "• SSD TRIM ve NVMe maksimum aktif güç\n\n"
                "DİKKAT: Ethernet ayarı uygulanırsa bağlantı birkaç saniye kesilebilir.\n"
                "Yalnızca AC/prize takılı güç profili agresifleştirilir.\n\n"
                "Uygulanmayacak riskli maddeler:\n"
                "• Defender veya Windows Event Log kapatma\n"
                "• Pagefile kapatma / RAM temizleyici döngüsü\n"
                "• x2APIC, useplatformclock veya disabledynamictick zorlama\n"
                "• DisablePagingExecutive, IoPageLockLimit, NonPagedPoolSize\n"
                "• Kalıcı IFEO oyun önceliği veya rastgele servis devre dışı bırakma\n"
                "• Güvenlik açıklarını kapatan mitigasyonları devre dışı bırakma\n\n"
                "Mikrofon, kamera, bildirimler ve uygulama bildirimleri korunur.\n"
                "Duvar kağıdı yolu, stili ve masaüstü arka planı korunur.\n"
                "Kişisel, oyun ve Windows sistem dosyaları silinmez."
            )
        else:
            warning = (
                "AKILLI BOOST uygulansın mı?\n\n"
                "Kişisel, oyun ve Windows sistem dosyaları silinmez."
            )

        if not messagebox.askyesno(APP_NAME, warning):
            return

        self._set_busy(True)
        self.main_progress.value = 0
        self.verify_var.set("Boost çalışıyor…")
        threading.Thread(
            target=self._boost_worker,
            daemon=True,
        ).start()

    def _boost_worker(self):
        wallpaper_state = self._capture_wallpaper_state()
        try:
            communication_result = repair_communication_features(
                self._callback
            )
            display_result = repair_alt_tab_display(
                self._callback
            )
            result = core.apply_boost(
                self._callback,
                self._progress_callback,
            )
            result["communication_protection"] = communication_result
            result["alt_tab_display_protection"] = display_result
            boost_option_ids = ["boost_visual_profile", *self._selected_option_ids()]
            result["extras"] = apply_selected_options(
                boost_option_ids,
                self._callback,
            )
            if self.boost_mode == "ultra":
                result["ultra_v53"] = apply_ultra_v53_extensions(
                    self.game_exe_var.get().strip(),
                    self._callback,
                )
            result["wallpaper_protected"] = self._restore_wallpaper_state(wallpaper_state)
            self._callback(
                "Görsel performans profili uygulandı; duvar kağıdı, ClearType, küçük resimler ve pencere içeriği korundu."
            )
            self.events.put(("done_boost", result))
        except Exception as exc:
            try:
                self._restore_wallpaper_state(wallpaper_state)
            except Exception:
                pass
            core.log_line(traceback.format_exc())
            self.events.put(
                (
                    "error",
                    f"BOOST tamamlanamadı:\n{exc}",
                )
            )

    def start_apply_selected(self):
        if self.busy: return
        if not messagebox.askyesno(APP_NAME, "Panelde açık olan seçenekler uygulansın mı?"): return
        self._set_busy(True); threading.Thread(target=self._selected_worker, daemon=True).start()
    def _selected_worker(self):
        try:
            repair_communication_features(self._callback)
            repair_alt_tab_display(self._callback)
            self.events.put(
                (
                    "done_selected",
                    apply_selected_options(
                        self._selected_option_ids(),
                        self._callback,
                    ),
                )
            )
        except Exception as exc:
            self.events.put(
                (
                    "error",
                    f"Seçili ayarlar uygulanamadı:\n{exc}",
                )
            )

    def start_restore(self):
        if self.busy:
            return
        has_windows_backup = core.BACKUP_FILE.exists()
        has_nvidia_backup = nvidia_profile_active()
        has_intel_backup = intel_performance_active()
        has_ethernet_backup = v49tools.ethernet_backup_exists()
        if (
            not has_windows_backup
            and not has_nvidia_backup
            and not has_intel_backup
            and not has_ethernet_backup
        ):
            messagebox.showinfo(
                APP_NAME,
                "Henüz geri alınacak Windows, NVIDIA, Intel veya Ethernet yedeği bulunamadı.",
            )
            return
        targets = []
        if has_windows_backup:
            targets.append("Windows / güç / Registry")
        if has_nvidia_backup:
            targets.append("NVIDIA Denetim Masası profili")
        if has_intel_backup:
            targets.append("Intel grafik güç planı")
        if has_ethernet_backup:
            targets.append("Ethernet adaptörü ayarları")
        if not messagebox.askyesno(
            APP_NAME,
            "Aşağıdaki yedekler ilk hâline döndürülsün mü?\n\n• "
            + "\n• ".join(targets),
        ):
            return
        self._set_busy(True)
        self.main_progress.value = 0
        self.status_var.set("Geri alma başlatıldı…")
        threading.Thread(target=self._restore_worker, daemon=True).start()

    def _restore_worker(self):
        result = {"windows": False, "nvidia": False, "intel": False, "ethernet": False, "warnings": []}
        try:
            if core.BACKUP_FILE.exists():
                core.restore_all(self._callback, self._progress_callback)
                result["windows"] = True
            else:
                self._callback("Windows yedeği yok; NVIDIA geri alma kontrol ediliyor…")

            if nvidia_profile_active():
                try:
                    nvidia_result = restore_nvidia_profile(
                        self._callback,
                        allow_download=True,
                    )
                    result["nvidia"] = bool(nvidia_result.get("restored"))
                except Exception as exc:
                    result["warnings"].append("NVIDIA: " + str(exc))
                    core.log_line(traceback.format_exc())

            if intel_performance_active():
                try:
                    intel_result = restore_intel_performance(self._callback)
                    result["intel"] = bool(intel_result.get("restored"))
                except Exception as exc:
                    result["warnings"].append("Intel: " + str(exc))
                    core.log_line(traceback.format_exc())

            if v49tools.ethernet_backup_exists():
                try:
                    ethernet_result = v49tools.restore_ethernet(self._callback)
                    result["ethernet"] = bool(ethernet_result.get("restored"))
                except Exception as exc:
                    result["warnings"].append("Ethernet: " + str(exc))
                    core.log_line(traceback.format_exc())

            self.events.put(("done_restore", result))
        except Exception as exc:
            core.log_line(traceback.format_exc())
            self.events.put(("error", f"Geri alma tamamlanamadı:\n{exc}"))

    def _poll_events(self):
        try:
            while True:
                event = self.events.get_nowait(); kind = event[0]
                if kind == "log": self.status_var.set(event[1]); self._append_log(event[1])
                elif kind == "progress": self.main_progress.value = event[1]
                elif kind == "tb_feature": self._tb_on_event(event[1], event[2])
                elif kind == "smart_scan_done":
                    payload = event[1]
                    self.smart_scan_busy = False
                    self.monitor_results = list(payload.get("monitors") or [])
                    self.detected_games = list(payload.get("games") or [])
                    self.system_check_results = list(payload.get("checks") or [])
                    if payload.get("xmp"):
                        self.xmp_data = payload.get("xmp")
                    self._render_monitor_cards(self.monitor_results)
                    self._render_game_cards(self.detected_games)
                    self._render_system_checks(self.system_check_results)
                    found_count = sum(1 for game in self.detected_games if game.get("found"))
                    bad_count = sum(1 for item in self.system_check_results if item.get("level") == "bad")
                    warning_count = sum(1 for item in self.system_check_results if item.get("level") == "warning")
                    self.smart_scan_status_var.set(f"Tarama tamamlandı: {len(self.monitor_results)} monitör • {found_count}/5 oyun • {bad_count} kritik • {warning_count} uyarı")
                    self.status_var.set("T-Booster Akıllı Sistem Taraması tamamlandı.")
                    self._append_log(self.smart_scan_status_var.get())
                elif kind == "smart_scan_error":
                    self.smart_scan_busy = False
                    self.smart_scan_status_var.set("Akıllı tarama tamamlanamadı: " + str(event[1]))
                    self.status_var.set("Akıllı sistem taraması hata verdi.")
                    self._append_log("AKILLI TARAMA HATASI: " + str(event[1]))
                elif kind == "hardware":
                    self.info = event[1]
                    windows_text = str(self.info.get("WindowsCaption") or "Windows") + f"\nBuild {self.info.get('Build')}"
                    self.hardware_vars["windows"].set(windows_text)
                    self.hardware_vars["cpu"].set(str(self.info.get("CPU")))
                    self.hardware_vars["board"].set(str(self.info.get("Board") or "Okunamadı"))
                    self.hardware_vars["bios"].set(str(self.info.get("BIOS") or "Okunamadı"))
                    self.hardware_vars["gpu"].set(str(self.info.get("GPU")))
                    self.hardware_vars["ram"].set(str(self.info.get("RAMText") or f"{self.info.get('RAM')} GB • {self.info.get('Modules')} modül"))
                    storage_value = str(self.info.get("DiskText") or "Disk bilgisi okunamadı")
                    self.hardware_vars["storage"].set(storage_value)
                    if self.storage_detail_text is not None and self.storage_detail_text.winfo_exists():
                        self.storage_detail_text.configure(state="normal")
                        self.storage_detail_text.delete("1.0", "end")
                        self.storage_detail_text.insert("1.0", storage_value)
                        self.storage_detail_text.configure(state="disabled")
                    if self.info.get("DiskProbeComplete"):
                        self._render_disk_info(self.info.get("DisksDetailed") or [])
                    self.status_var.set("Hazır — donanım ve canlı izleme aktif.")
                elif kind == "hardware_error":
                    self.disk_info_status_var.set("SMART sorgusu kısmen okunamadı; desteklenen diskler listelendi.")
                    self._append_log("Donanım analizi kısmen okunamadı: " + event[1])
                elif kind == "drivers":
                    data = event[1]
                    self.driver_data = data
                    if not data.get("ok"):
                        error = data.get("error", "Donanım algılanamadı.")
                        self.driver_vars["status"].set(error)
                        self.driver_vars["gpu"].set("Ekran kartı: Okunamadı")
                        self.driver_vars["gpu_route"].set("Resmî ekran kartı sayfası belirlenemedi.")
                        self.driver_vars["board"].set("Anakart: Okunamadı")
                        self.driver_vars["board_route"].set("Resmî anakart destek sayfası belirlenemedi.")
                    else:
                        gpu_names = data.get("gpu_names") or []
                        gpu_descriptions = data.get("gpu_descriptions") or gpu_names
                        gpu_vendors = data.get("gpu_vendors") or []
                        labels = {"nvidia": "NVIDIA", "amd": "AMD", "intel": "Intel"}
                        self.driver_vars["gpu"].set("Ekran kartı: " + (", ".join(gpu_descriptions) if gpu_descriptions else "Bilinmiyor"))
                        if gpu_vendors:
                            self.driver_vars["gpu_route"].set("Algılanan üretici: " + ", ".join(labels.get(item, item.upper()) for item in gpu_vendors) + " — resmî sürücü sayfasına yönlendirilecek.")
                        else:
                            self.driver_vars["gpu_route"].set("NVIDIA, AMD veya Intel üreticisi algılanamadı.")
                        manufacturer = data.get("board_manufacturer", "Bilinmiyor")
                        model = data.get("board_model", "Bilinmiyor")
                        version = data.get("board_version", "")
                        board_text = f"Anakart: {manufacturer} — {model}"
                        if version and version.casefold() not in ("none", "default string", "to be filled by o.e.m."):
                            board_text += f" ({version})"
                        self.driver_vars["board"].set(board_text)
                        self._set_driver_brand_label(
                            self.gpu_brand_label,
                            gpu_vendors[0] if gpu_vendors else "unknown",
                        )
                        self._set_driver_brand_label(
                            self.board_brand_label,
                            data.get("board_vendor", "unknown"),
                        )
                        if motherboard_support_url(data):
                            self.driver_vars["board_route"].set(f"{manufacturer} resmî destek merkezi açılacak; model panoya kopyalanacak: {model}")
                        else:
                            self.driver_vars["board_route"].set("Bu üretici için resmî destek adresi otomatik eşleştirilemedi.")
                        self.driver_vars["status"].set("Donanım algılandı. Ekran kartı ve anakart sürücü sayfaları hazır.")
                        self._append_log("Sürücü Merkezi donanımı algıladı: " + ", ".join(gpu_names) + f" / {manufacturer} {model}")
                elif kind == "xmp":
                    data=event[1]; self.xmp_data=data
                    if not data.get("ok"):
                        error=data.get("error","RAM profili okunamadı."); self.xmp_vars["status"].set(error); self.xmp_vars["board"].set("Anakart: Okunamadı"); self.xmp_vars["bios"].set("BIOS: Okunamadı"); self.xmp_vars["summary"].set("Bellek özeti okunamadı"); self.xmp_vars["profile"].set(error); self.xmp_vars["modules"].set("RAM modülleri listelenemedi.")
                        if hasattr(self,"xmp_warning_label") and self.xmp_warning_label.winfo_exists(): self.xmp_warning_label.configure(fg=self.palette["RED"])
                    else:
                        self.xmp_vars["status"].set("RAM ve anakart analizi tamamlandı."); self.xmp_vars["board"].set(f"Anakart: {data['board']}"); self.xmp_vars["bios"].set(f"BIOS sürümü: {data['bios']}"); self.xmp_vars["summary"].set(f"{data['module_count']} modül • {data['total_gb']:.0f} GB toplam • {data['configured_mhz'] or '—'} MHz aktif • {data['rated_mhz'] or '—'} MHz bildirilen"); self.xmp_vars["profile"].set(data["profile_hint"]); self.xmp_vars["modules"].set(data["modules_text"])
                        if hasattr(self,"xmp_warning_label") and self.xmp_warning_label.winfo_exists(): self.xmp_warning_label.configure(fg=self.palette["RED"] if data.get("mixed") else self.palette["GREEN"])
                        self._append_log("D.O.C.P./XMP analizi tamamlandı: "+("karışık RAM algılandı." if data.get("mixed") else "modüller uyumlu görünüyor."))
                elif kind == "metrics":
                    metrics = event[1]; cpu = metrics["cpu"]; gpu = metrics["gpu"]; ram = metrics["ram"]; disk = metrics["disk"]
                    self.metric_targets["cpu"] = cpu["percent"]; self.metric_vars["cpu"].set(f"{cpu['percent']:.0f}% kullanım" + (f" • {cpu['temp']:.0f}°C" if cpu['temp'] is not None else " • sıcaklık okunamadı"))
                    if gpu["percent"] is None:
                        self.metric_targets["gpu"] = 0
                        self.metric_vars["gpu"].set("GPU kullanımı okunamadı")
                    else:
                        self.metric_targets["gpu"] = gpu["percent"]
                        gpu_parts = [f"{gpu['percent']:.0f}%"]
                        if gpu.get("engine"):
                            gpu_parts.append(str(gpu["engine"]))
                        if gpu.get("temp") is not None:
                            gpu_parts.append(f"{gpu['temp']:.0f}°C")
                        if gpu.get("vram_used") is not None and gpu.get("vram_total") is not None:
                            gpu_parts.append(f"{gpu['vram_used']:.0f}/{gpu['vram_total']:.0f} MB")
                        self.metric_vars["gpu"].set(" • ".join(gpu_parts))

                    self.metric_targets["ram"] = ram["percent"]
                    self.metric_vars["ram"].set(
                        f"{ram['used_gb']:.1f}/{ram['total_gb']:.1f} GB"
                        f" • %{ram['percent']:.0f}"
                        f" • {ram['free_gb']:.1f} GB boş"
                    )
                    self.metric_targets["disk"] = disk["percent"]; self.metric_vars["disk"].set(f"{disk['free_gb']:.0f} GB boş / {disk['total_gb']:.0f} GB • %{disk['percent']:.0f} dolu")
                elif kind == "benchmark_done":
                    self._set_busy(False)
                    result = event[1] or {}
                    mode = str(result.get("mode", "test"))
                    label = "ÖNCE" if mode == "before" else "SONRA"
                    summary = (
                        f"{label}: Ortalama {result.get('average_fps',0):.1f} FPS • "
                        f"1% Low {result.get('one_percent_low',0):.1f} • "
                        f"0.1% Low {result.get('point_one_percent_low',0):.1f} • "
                        f"Frametime {result.get('average_frametime_ms',0):.2f} ms • "
                        f"Takılma {result.get('stutter_count',0)}"
                    )
                    self.benchmark_status_var.set(label + " testi tamamlandı")
                    state = v50tools.benchmark_state()
                    lines = []
                    for key, title in (("before", "ÖNCE"), ("after", "SONRA")):
                        item = state.get(key)
                        if isinstance(item, dict):
                            lines.append(
                                f"{title}: {item.get('average_fps',0):.1f} FPS | "
                                f"1% {item.get('one_percent_low',0):.1f} | "
                                f"{item.get('average_frametime_ms',0):.2f} ms"
                            )
                    self.benchmark_result_var.set("\n".join(lines) if lines else summary)
                    self.verify_var.set(summary)
                    messagebox.showinfo(APP_NAME, summary)
                elif kind == "benchmark_error":
                    self._set_busy(False)
                    self.benchmark_status_var.set("FPS testi tamamlanamadı")
                    self._append_log("BENCHMARK HATASI: " + str(event[1]))
                    messagebox.showerror(
                        APP_NAME,
                        "FPS testi tamamlanamadı:\n\n" + str(event[1]),
                    )
                elif kind == "restore_point_done":
                    self._set_busy(False)
                    self.backup_center_status_var.set("Windows geri yükleme noktası oluşturuldu")
                    if self.backup_text_widget is not None and self.backup_text_widget.winfo_exists():
                        self.backup_text_widget.configure(state="normal")
                        self.backup_text_widget.delete("1.0", "end")
                        self.backup_text_widget.insert("1.0", self._backup_status_text())
                        self.backup_text_widget.configure(state="disabled")
                    messagebox.showinfo(APP_NAME, "T-Booster geri yükleme noktası oluşturuldu.")
                elif kind == "restore_point_error":
                    self._set_busy(False)
                    self.backup_center_status_var.set("Geri yükleme noktası oluşturulamadı")
                    messagebox.showwarning(
                        APP_NAME,
                        "Geri yükleme noktası oluşturulamadı:\n\n"
                        + str(event[1])
                        + "\n\nWindows aynı 24 saat içinde ikinci noktayı reddedebilir veya Sistem Koruması kapalı olabilir.",
                    )
                elif kind == "app_reinstall_done":
                    self._set_busy(False)
                    result = event[1] or {}
                    if result.get("restored"):
                        self.app_recovery_status_var.set(
                            "Yeniden kuruldu: " + str(result.get("label"))
                        )
                        messagebox.showinfo(
                            APP_NAME,
                            "Uygulama yeniden kaydedildi/kuruldu:\n\n"
                            + str(result.get("label")),
                        )
                    else:
                        self.app_recovery_status_var.set(
                            "Yerel paket bulunamadı — Store açılıyor"
                        )
                        url = result.get("store_url")
                        if url:
                            webbrowser.open(str(url))
                        messagebox.showinfo(
                            APP_NAME,
                            "Yerel Appx paketi bulunamadı. Microsoft Store araması açıldı.",
                        )
                elif kind == "app_reinstall_error":
                    self._set_busy(False)
                    self.app_recovery_status_var.set("Uygulama kurtarma başarısız")
                    messagebox.showerror(
                        APP_NAME,
                        "Uygulama yeniden kurulamadı:\n\n" + str(event[1]),
                    )
                elif kind == "microsoft_apps_removed":
                    self._set_busy(False)
                    result = event[1] or {}
                    removed = result.get("removed") or []
                    failed = result.get("failed") or []
                    skipped = result.get("not_installed") or []
                    self.microsoft_apps_status_var.set(
                        f"Kaldırılan: {len(removed)} • Başarısız: {len(failed)} • Kurulu değil: {len(skipped)}"
                    )
                    self.verify_var.set(
                        f"Microsoft uygulama temizliği tamamlandı: {len(removed)} kaldırıldı"
                    )
                    self._append_log(
                        "Microsoft uygulama temizliği: "
                        + f"{len(removed)} kaldırıldı, {len(failed)} başarısız."
                    )
                    details = (
                        f"İşlem tamamlandı.\n\n"
                        f"Kaldırılan uygulama: {len(removed)}\n"
                        f"Başarısız: {len(failed)}\n"
                        f"Kurulu olmayan hedef: {len(skipped)}"
                    )
                    if removed:
                        details += "\n\nKaldırılanlar:\n• " + "\n• ".join(
                            str(item.get("label") or item.get("name") or "Bilinmiyor")
                            for item in removed
                        )
                    if failed:
                        details += "\n\nKaldırılamayanlar:\n• " + "\n• ".join(
                            str(item.get("label") or item.get("name") or "Bilinmiyor")
                            for item in failed
                        )
                    messagebox.showinfo(APP_NAME, details)
                elif kind == "error_microsoft_apps":
                    self._set_busy(False)
                    self.microsoft_apps_status_var.set(
                        "Microsoft uygulama temizliği tamamlanamadı"
                    )
                    self._append_log(
                        "MICROSOFT UYGULAMA TEMİZLİĞİ HATASI: " + str(event[1])
                    )
                    messagebox.showerror(
                        APP_NAME,
                        "Microsoft uygulamaları kaldırılamadı:\n\n" + str(event[1]),
                    )
                elif kind == "game_started":
                    self.game_status_var.set("Oyun çalışıyor: " + str(event[1]))
                    self.status_var.set("T-Booster oyun oturumu aktif — oyun kapanınca ayarlar geri dönecek.")
                    self._append_log("T-Booster oyun oturumu başlatıldı: " + str(event[1]))
                elif kind == "game_finished":
                    self.game_session_active = False
                    result = event[1] or {}
                    self.game_status_var.set("Oyun kapandı — timer ve önceki güç planı geri döndü")
                    self.status_var.set("Oyun oturumu tamamlandı.")
                    messagebox.showinfo(APP_NAME, "Oyun oturumu tamamlandı.\n\nÇıkış kodu: " + str(result.get("exit_code")) + "\nÖnceki güç planı ve timer isteği geri bırakıldı.")
                elif kind == "error_game":
                    self.game_session_active = False
                    self.game_status_var.set("Oyun oturumu başlatılamadı")
                    self._append_log("OYUN OTURUMU HATASI: " + str(event[1]))
                    messagebox.showerror(APP_NAME, "Oyun oturumu başlatılamadı:\n\n" + str(event[1]))
                elif kind == "network_done":
                    self._set_busy(False)
                    result = event[1] or {}
                    names = ", ".join(result.get("adapters") or [])
                    self.network_status_var.set("Aktif profil: " + names)
                    self.verify_var.set("Ethernet düşük gecikme profili yedekli olarak uygulandı")
                    messagebox.showinfo(APP_NAME, "Ethernet profili uygulandı.\n\nAdaptör: " + names + "\nRSS açık, güç tasarrufu kapalı." + ("\nInterrupt Moderation kapatma denendi." if result.get("interrupt_moderation_off") else ""))
                elif kind == "network_restored":
                    self._set_busy(False)
                    self.network_status_var.set("Ethernet ayarları yedekten geri alındı")
                    self.verify_var.set("Ethernet yedeği geri yüklendi")
                    messagebox.showinfo(APP_NAME, "Ethernet adaptörü önceki ayarlarına döndürüldü.")
                elif kind == "nvidia_game_done":
                    self._set_busy(False)
                    result = event[1] or {}
                    self.nvidia_game_status_var.set("Aktif oyun profili: " + str(result.get("profile", "T-BOOSTER GAME")))
                    self.verify_var.set("NVIDIA oyun bazlı profil uygulandı")
                    messagebox.showinfo(APP_NAME, "NVIDIA oyun profili uygulandı.\n\nEXE: " + Path(str(result.get("exe", ""))).name + "\nGlobal profil yerine seçilen oyun için ayar oluşturuldu.\n\nTüm Ayarları Geri Al ile NVIDIA yedeği geri yüklenebilir.")
                elif kind == "bios_done":
                    self._set_busy(False)
                    data = event[1] or {}
                    gpus = ", ".join(data.get("GPUs") or [])
                    recs = data.get("Recommendations") or []
                    summary = (
                        "Firmware: " + str(data.get("Firmware", "—")) +
                        " • Secure Boot: " + str(data.get("SecureBoot", "—")) +
                        " • Disk: " + str(data.get("PartitionStyle", "—")) + "\n" +
                        "Anakart: " + str(data.get("BoardManufacturer", "—")) + " " + str(data.get("BoardProduct", "—")) + "\n" +
                        "BIOS: " + str(data.get("BiosVersion", "—")) + " (" + str(data.get("BiosDate", "—")) + ")\n" +
                        "GPU: " + gpus + "\n" +
                        "Re-Size BAR: " + str(data.get("ResizableBAR", "—")) + "\n\nÖneriler:\n• " + "\n• ".join(recs)
                    )
                    self.bios_status_var.set(summary)
                    self.verify_var.set("BIOS / Re-Size BAR analizi tamamlandı")
                    self._append_log("BIOS/ReBAR analizi tamamlandı: " + str(data.get("Firmware")) + ", " + str(data.get("ResizableBAR")))
                elif kind == "done_real_fps":
                    self._set_busy(False)
                    self.main_progress.value = 100
                    result = event[1] or {}
                    safe = result.get("safe_options") or {}
                    advanced = result.get("advanced") or {}
                    analysis = result.get("analysis") or {}
                    checks = list(analysis.get("checks") or [])
                    bad_count = sum(1 for item in checks if item.get("level") == "bad")
                    warning_count = sum(1 for item in checks if item.get("level") == "warning")
                    warnings = list(result.get("warnings") or [])
                    target = str(result.get("game_exe") or "")
                    self.verify_var.set(
                        f"Gerçek FPS Modu tamamlandı • {bad_count} kritik • {warning_count} uyarı"
                    )
                    self.status_var.set("Gerçek FPS Modu başarıyla tamamlandı.")
                    if analysis:
                        self.monitor_results = list(analysis.get("monitors") or [])
                        self.detected_games = list(analysis.get("games") or [])
                        self.system_check_results = checks
                        if analysis.get("xmp"):
                            self.xmp_data = analysis.get("xmp")
                        self._render_monitor_cards(self.monitor_results)
                        self._render_game_cards(self.detected_games)
                        self._render_system_checks(self.system_check_results)
                    message = (
                        "GERÇEK FPS MODU tamamlandı.\n\n"
                        f"Güvenli panel adımı: {safe.get('applied', 0)}\n"
                        f"Gelişmiş ek adım: {advanced.get('total_applied', 0)}\n"
                        f"Oyun hedefi: {Path(target).name if target else 'Bulunamadı / seçilmedi'}\n"
                        f"Sistem kontrolü: {bad_count} kritik, {warning_count} uyarı\n"
                        f"Atlanan/uyarı: {len(warnings)}\n\n"
                        "HAGS, MPO, overclock ve güvenlik özellikleri zorla değiştirilmedi.\n"
                        "Değişiklikler Tüm Ayarları Geri Al ile döndürülebilir.\n\n"
                        "Bilgisayar yeniden başlatılsın mı?"
                    )
                    if messagebox.askyesno(APP_NAME, message):
                        core.run_command([
                            "shutdown.exe", "/r", "/t", "5", "/c",
                            "T-Booster Gerçek FPS Modu tamamlandı.",
                        ])
                        self.animate_close()
                elif kind == "done_selected": self._set_busy(False); result = event[1]; self.main_progress.value = 100; self.verify_var.set(f"{result['applied']} panel seçeneği uygulandı"); messagebox.showinfo(APP_NAME, f"Seçili ayarlar tamamlandı.\n\nUygulanan seçenek: {result['applied']}")
                elif kind == "done_boost":
                    self._set_busy(False)
                    self.main_progress.value = 100
                    result = event[1]
                    verification = result["verification"]
                    extras = result.get("extras", {})
                    self.verify_var.set(
                        f"Doğrulama {verification['passed']}/{verification['total']}"
                        f" • Panel {extras.get('applied', 0)}"
                    )
                    message = (
                        "T-BOOST tamamlandı.\n\n"
                        f"Doğrulama: {verification['passed']}/{verification['total']}\n"
                        f"Panel seçeneği: {extras.get('applied', 0)}\n"
                        f"MSI Mode: {result.get('msi', 0) + extras.get('msi', 0)}\n\n"
                        "Yeniden başlatılsın mı?"
                    )
                    if messagebox.askyesno(APP_NAME, message):
                        core.run_command([
                            "shutdown.exe", "/r", "/t", "5", "/c",
                            "T-BOOSTER tamamlandı.",
                        ])
                        self.animate_close()
                elif kind == "done_amd":
                    self._set_busy(False)
                    self.main_progress.value = 100
                    result = event[1] or {}
                    self._copy_amd_performance_checklist()
                    opened = bool(result.get("amd_software_opened"))
                    gpu_text = ", ".join(
                        result.get("gpu_names") or ["AMD Radeon GPU"]
                    )
                    self.status_var.set(
                        "AMD güvenli maksimum performans ön ayarı uygulandı."
                    )
                    self.verify_var.set(
                        "AMD Windows/GPU performans ayarları tamamlandı"
                    )
                    message = (
                        "AMD PERFORMANS ÖN AYARI tamamlandı.\n\n"
                        f"GPU: {gpu_text}\n"
                        "T-Booster Windows/GPU güç ayarları uygulandı.\n"
                        "AMD sürücü performans listesi panoya kopyalandı.\n"
                    )
                    if opened:
                        message += "AMD Software açıldı."
                    else:
                        message += (
                            "AMD Software otomatik açılamadı; Başlat menüsünden "
                            "AMD Software uygulamasını aç."
                        )
                    messagebox.showinfo(APP_NAME, message)
                elif kind == "done_intel":
                    self._set_busy(False)
                    self.main_progress.value = 100
                    result = event[1] or {}
                    intel_result = result.get("intel") or {}
                    gpu_text = ", ".join(
                        result.get("gpu_names") or ["Intel GPU"]
                    )
                    supported = bool(intel_result.get("supported"))
                    self.status_var.set(
                        "Intel güvenli maksimum performans ön ayarı uygulandı."
                    )
                    if supported:
                        self.verify_var.set(
                            "Intel Graphics güç planı yedeklendi ve maksimum performansa alındı"
                        )
                        detail = (
                            "Intel Graphics Power Plan (prize takılı): Maximum Performance.\n"
                            "Batarya Intel grafik profili değiştirilmedi.\n\n"
                            "Eski değer TÜM AYARLARI GERİ AL düğmesiyle geri yüklenebilir."
                        )
                    else:
                        self.verify_var.set(
                            "Windows/GPU performans ayarları tamamlandı; Intel güç seçeneği sürücüde sunulmadı"
                        )
                        detail = (
                            "Windows/GPU performans ayarları uygulandı.\n"
                            "Bu Intel sürücüsü Intel Graphics Power Plan değerini Windows güç API'sinde sunmadığı için "
                            "sürücü içi güç değeri otomatik değiştirilemedi."
                        )
                    messagebox.showinfo(
                        APP_NAME,
                        "INTEL MAKSİMUM PERFORMANS ön ayarı tamamlandı.\n\n"
                        f"GPU: {gpu_text}\n"
                        + detail,
                    )
                elif kind == "done_nvidia":
                    self._set_busy(False)
                    self.main_progress.value = 100
                    result = event[1]
                    gpu_text = ", ".join(
                        result.get("gpu_names") or ["NVIDIA GPU"]
                    )
                    self.status_var.set(
                        "NVIDIA maksimum performans profili uygulandı."
                    )
                    self.verify_var.set(
                        "NVIDIA profili yedeklendi ve uygulandı"
                    )
                    messagebox.showinfo(
                        APP_NAME,
                        "NVIDIA MAKSİMUM PERFORMANS profili uygulandı.\n\n"
                        f"GPU: {gpu_text}\n"
                        "G-SYNC/VRR ve V-Sync profil ayarları kapalı.\n"
                        "Güç yönetimi maksimum performansta.\n\n"
                        "Eski profil TÜM AYARLARI GERİ AL düğmesiyle "
                        "geri yüklenebilir.",
                    )
                elif kind == "done_restore":
                    self._set_busy(False)
                    self.main_progress.value = 100
                    result = event[1] or {}
                    restored = []
                    if result.get("windows"):
                        restored.append("Windows / güç / Registry")
                    if result.get("nvidia"):
                        restored.append("NVIDIA profili")
                    if result.get("intel"):
                        restored.append("Intel grafik güç planı")
                    if result.get("ethernet"):
                        restored.append("Ethernet adaptörü")
                    warnings = result.get("warnings") or []
                    self.status_var.set("Geri alma tamamlandı.")
                    self.verify_var.set(
                        "Yedeklenmiş ayarlar ilk hâline döndürüldü"
                    )
                    message = "Geri alma tamamlandı."
                    if restored:
                        message += (
                            "\n\nGeri yüklenenler:\n• "
                            + "\n• ".join(restored)
                        )
                    if warnings:
                        message += (
                            "\n\nUyarılar:\n• "
                            + "\n• ".join(warnings)
                        )
                    message += "\n\nŞimdi yeniden başlatılsın mı?"
                    if messagebox.askyesno(APP_NAME, message):
                        core.run_command([
                            "shutdown.exe", "/r", "/t", "5", "/c",
                            "T-BOOSTER geri alma tamamlandı.",
                        ])
                        self.animate_close()
                elif kind == "error": self._set_busy(False); self.main_progress.value = 0; self._append_log("HATA: " + event[1]); messagebox.showerror(APP_NAME, event[1])
        except queue.Empty: pass
        self.root.after(80, self._poll_events)

    def run(self): self.root.mainloop()


def show_startup_error(exc):
    details = traceback.format_exc(); path = core.DESKTOP / "T_BOOSTER_CRASH_LOG.txt"
    try: path.write_text(details, encoding="utf-8")
    except Exception: pass
    try: ctypes.windll.user32.MessageBoxW(None, f"Program açılırken hata oluştu.\n\n{exc}\n\nGünlük: {path}", APP_NAME, 0x10)
    except Exception: pass


def main():
    if os.name != "nt": raise SystemExit("T-BOOSTER yalnızca Windows 10/11 üzerinde çalışır.")
    core.ensure_directories(); ensure_admin()
    if not acquire_single_instance():
        ctypes.windll.user32.MessageBoxW(None, "T-BOOSTER zaten açık veya başlatılıyor.", APP_NAME, 0x40); return
    app = TBoosterApp(); app.run()


if __name__ == "__main__":
    try: main()
    except SystemExit: raise
    except Exception as exc: show_startup_error(exc); raise
