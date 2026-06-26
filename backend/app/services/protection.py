from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings

CORE_PROCESS_NAMES = {
    "system",
    "registry",
    "wininit",
    "winlogon",
    "services",
    "lsass",
    "csrss",
    "smss",
    "svchost",
    "dwm",
    "memcompression",
    "spoolsv",
    "taskmgr",
    "conhost",
    "wmiprvse",
    "runtimebroker",
    "sihost",
    "fontdrvhost",
    "dashost",
    "ctfmon",
    "explorer",
    "searchindexer",
    "searchui",
    "startmenuexperiencehost",
    "shellexperiencehost",
    "securityhealthservice",
    "audiodg",
    "systemsettings",
    "textinputhost",
    "applicationframehost",
    "msmpeng",
    "nissrv",
    "smartscreen",
    "kernel_task",
    "launchd",
    "syslogd",
    "systemd",
    "kthreadd",
    "dbus-daemon",
    "xorg",
    "wayland",
}


def is_protected_process(name: str | None, exe: str | None = None, command: str | None = None) -> bool:
    process_name = (name or "").lower()
    process_stem = Path(process_name).stem
    if process_stem in CORE_PROCESS_NAMES:
        return True

    keywords = set(get_settings().protected_keywords)
    flexible_keywords = keywords - CORE_PROCESS_NAMES - {"system"}
    text = " ".join([process_name, exe or "", command or ""]).lower()
    return any(keyword in text for keyword in flexible_keywords)
