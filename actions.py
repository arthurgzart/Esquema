"""
JARVIS System Actions — Windows 10 Edition
Replaces AppleScript with PowerShell, subprocess, and win32 APIs
"""

import os
import re
import sys
import json
import time
import asyncio
import logging
import subprocess
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger("jarvis.actions")

# Outlook COM availability — set to False once if Outlook desktop is not installed
_outlook_available = True

DEFAULT_BROWSER = os.getenv("DEFAULT_BROWSER", "chrome")
PROJECTS_DIR = Path(os.getenv("PROJECTS_DIR", str(Path.home() / "Desktop")))
if not PROJECTS_DIR.exists():
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)


# ── Browser Actions ──

def _get_browser_path() -> str:
    """Find browser executable on Windows."""
    browsers = {
        "chrome": [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ],
        "edge": [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ],
        "firefox": [
            r"C:\Program Files\Mozilla Firefox\firefox.exe",
            r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
        ],
    }
    for path in browsers.get(DEFAULT_BROWSER, browsers["chrome"]):
        if Path(path).exists():
            return path
    # Fallback: try all browsers
    for browser_paths in browsers.values():
        for path in browser_paths:
            if Path(path).exists():
                return path
    return "start"  # Windows default handler


def open_browser(url: str, browser: str = None) -> dict:
    """Open URL in browser."""
    try:
        browser = browser or DEFAULT_BROWSER
        browser_path = _get_browser_path()
        if browser_path == "start":
            os.startfile(url)
        else:
            subprocess.Popen([browser_path, url], creationflags=subprocess.DETACHED_PROCESS)
        return {"success": True, "confirmation": f"Opening {url} in {browser}, sir."}
    except Exception as e:
        logger.error(f"Browser open failed: {e}")
        return {"success": False, "confirmation": f"Couldn't open the browser: {e}"}


def open_terminal(command: str = "") -> dict:
    """Open Windows Terminal or cmd with optional command."""
    try:
        # Try Windows Terminal first
        wt_path = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\wt.exe")
        if Path(wt_path).exists():
            if command:
                subprocess.Popen([wt_path, "cmd", "/k", command],
                                 creationflags=subprocess.DETACHED_PROCESS)
            else:
                subprocess.Popen([wt_path], creationflags=subprocess.DETACHED_PROCESS)
        else:
            # Fallback to cmd
            if command:
                subprocess.Popen(["cmd", "/k", command],
                                 creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                subprocess.Popen(["cmd"],
                                 creationflags=subprocess.CREATE_NEW_CONSOLE)
        return {"success": True, "confirmation": "Terminal is open, sir."}
    except Exception as e:
        return {"success": False, "confirmation": f"Terminal failed: {e}"}


def open_claude_in_project(project_dir: str, prompt: str) -> dict:
    """Open Claude Code in a project directory."""
    try:
        project_path = Path(project_dir)
        project_path.mkdir(parents=True, exist_ok=True)

        # Write prompt file
        prompt_file = project_path / ".jarvis_prompt.md"
        prompt_file.write_text(prompt, encoding="utf-8")

        # Launch Claude Code in new terminal
        cmd = f'cd /d "{project_path}" && type .jarvis_prompt.md | claude -p --dangerously-skip-permissions'

        wt_path = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\wt.exe")
        if Path(wt_path).exists():
            subprocess.Popen([wt_path, "cmd", "/k", cmd],
                             creationflags=subprocess.DETACHED_PROCESS)
        else:
            subprocess.Popen(["cmd", "/k", cmd],
                             creationflags=subprocess.CREATE_NEW_CONSOLE)

        return {
            "success": True,
            "confirmation": "Claude Code is on it, sir.",
            "project_dir": str(project_path)
        }
    except Exception as e:
        return {"success": False, "confirmation": f"Couldn't launch Claude Code: {e}"}


def get_chrome_tab_info() -> dict:
    """Get active Chrome tab info via PowerShell UI Automation."""
    try:
        ps_script = """
        Add-Type -AssemblyName UIAutomationClient
        $chrome = Get-Process chrome -ErrorAction SilentlyContinue | Where-Object {$_.MainWindowTitle -ne ""} | Select-Object -First 1
        if ($chrome) {
            $title = $chrome.MainWindowTitle
            Write-Output $title
        } else {
            Write-Output "No Chrome window found"
        }
        """
        result = subprocess.run(
            ["powershell", "-Command", ps_script],
            capture_output=True, text=True, timeout=5
        )
        title = result.stdout.strip()
        return {"title": title, "url": ""}
    except Exception:
        return {"title": "", "url": ""}


# ── Outlook Calendar (Windows) ──

def get_outlook_events() -> list[dict]:
    """Read today's events from Outlook calendar via win32com."""
    global _outlook_available
    if not _outlook_available:
        return []
    try:
        import win32com.client
        outlook = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
        calendar = outlook.GetDefaultFolder(9)  # olFolderCalendar

        from datetime import datetime, timedelta
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow = today + timedelta(days=1)

        items = calendar.Items
        items.Sort("[Start]")
        items.IncludeRecurrences = True
        restriction = f"[Start] >= '{today.strftime('%m/%d/%Y')}' AND [Start] < '{tomorrow.strftime('%m/%d/%Y')}'"
        items = items.Restrict(restriction)

        events = []
        for item in items:
            events.append({
                "title": item.Subject,
                "start": str(item.Start),
                "end": str(item.End),
                "location": getattr(item, "Location", ""),
                "all_day": item.AllDayEvent,
            })
        return events
    except ImportError:
        _outlook_available = False
        logger.warning("pywin32 not installed — Outlook integration disabled")
        return []
    except Exception as e:
        if "Invalid class string" in str(e) or "-2147221005" in str(e):
            _outlook_available = False
            logger.info("Outlook desktop not installed — Outlook integration disabled for this session")
        else:
            logger.warning(f"Outlook calendar error: {e}")
        return []


def format_events_for_context(events: list[dict]) -> str:
    if not events:
        return "No events scheduled today."
    lines = ["TODAY'S CALENDAR:"]
    for e in events:
        if e.get("all_day"):
            lines.append(f"  [All Day] {e['title']}")
        else:
            lines.append(f"  [{e['start']}] {e['title']}")
    return "\n".join(lines)


def format_schedule_summary(events: list[dict]) -> str:
    if not events:
        return "Sua agenda está limpa hoje, senhor."
    count = len(events)
    if count == 1:
        return f"Um evento hoje: {events[0]['title']}."
    return f"Você tem {count} eventos hoje. Próximo: {events[0]['title']}."


# ── Windows Mail (read-only) ──

def get_outlook_unread() -> dict:
    """Get unread email count from Outlook."""
    global _outlook_available
    if not _outlook_available:
        return {"total": 0, "accounts": {}}
    try:
        import win32com.client
        outlook = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
        inbox = outlook.GetDefaultFolder(6)  # olFolderInbox
        unread = inbox.UnReadItemCount
        return {"total": unread, "accounts": {"Inbox": unread}}
    except Exception as e:
        if "Invalid class string" in str(e) or "-2147221005" in str(e):
            _outlook_available = False
            logger.info("Outlook desktop not installed — mail integration disabled for this session")
        else:
            logger.warning(f"Outlook mail error: {e}")
        return {"total": 0, "accounts": {}}


def get_recent_emails(count: int = 10) -> list[dict]:
    """Get recent emails from Outlook."""
    global _outlook_available
    if not _outlook_available:
        return []
    try:
        import win32com.client
        outlook = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
        inbox = outlook.GetDefaultFolder(6)
        items = inbox.Items
        items.Sort("[ReceivedTime]", True)

        messages = []
        for i, item in enumerate(items):
            if i >= count:
                break
            messages.append({
                "sender": str(getattr(item, "SenderName", "")),
                "subject": str(getattr(item, "Subject", "")),
                "date": str(getattr(item, "ReceivedTime", "")),
                "read": not item.UnRead,
                "preview": str(getattr(item, "Body", ""))[:150],
            })
        return messages
    except Exception as e:
        if "Invalid class string" in str(e) or "-2147221005" in str(e):
            _outlook_available = False
            logger.info("Outlook desktop not installed — email integration disabled for this session")
        else:
            logger.warning(f"Outlook email error: {e}")
        return []


def format_unread_summary(unread: dict) -> str:
    total = unread.get("total", 0)
    if total == 0:
        return "Caixa de entrada limpa, senhor."
    return f"Você tem {total} mensagens não lidas, senhor."


# ── Screen Capture (Windows) ──

def capture_screen() -> Optional[str]:
    """Capture screen using Windows API."""
    try:
        import ctypes
        from ctypes import wintypes

        # Get list of visible windows
        windows = []
        def enum_callback(hwnd, _):
            if ctypes.windll.user32.IsWindowVisible(hwnd):
                length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    ctypes.windll.user32.GetWindowTextW(hwnd, buff, length + 1)
                    windows.append(buff.value)
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.POINTER(ctypes.c_int))
        ctypes.windll.user32.EnumWindows(WNDENUMPROC(enum_callback), 0)

        filtered = [w for w in windows if w and w not in ("Program Manager", "Settings")]
        return "ACTIVE WINDOWS:\n" + "\n".join(f"  - {w}" for w in filtered[:15])
    except Exception as e:
        return f"Screen capture unavailable: {e}"


# ── Project Scanner (Windows) ──

def scan_projects() -> list[dict]:
    """Scan Desktop/Projects for git repos."""
    projects = []
    for item in PROJECTS_DIR.iterdir():
        if item.is_dir() and (item / ".git").exists():
            branch = "main"
            head_file = item / ".git" / "HEAD"
            if head_file.exists():
                head_content = head_file.read_text().strip()
                if head_content.startswith("ref: refs/heads/"):
                    branch = head_content.replace("ref: refs/heads/", "")
            projects.append({
                "name": item.name,
                "path": str(item),
                "branch": branch,
            })
    return projects


# ── Action Router ──

def _generate_project_name(prompt: str) -> str:
    words = re.findall(r'[a-z]+', prompt.lower())
    stop = {"a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
            "of", "with", "by", "is", "it", "my", "me", "i", "build", "create",
            "make", "write", "code", "app", "please", "can", "you", "want"}
    meaningful = [w for w in words if w not in stop and len(w) > 2][:4]
    if not meaningful:
        meaningful = ["project"]
    return "-".join(meaningful)


async def execute_action(intent: dict, projects: list[dict]) -> dict:
    """Route action by type."""
    action = intent.get("action", "")
    target = intent.get("target", "")

    if action == "BROWSE":
        if target.startswith("http"):
            return open_browser(target)
        else:
            return open_browser(f"https://www.google.com/search?q={target}")

    elif action == "OPEN_TERMINAL":
        return open_terminal()

    elif action == "BUILD":
        project_name = _generate_project_name(target)
        project_dir = str(PROJECTS_DIR / project_name)
        return open_claude_in_project(project_dir, target)

    elif action == "PROMPT_PROJECT":
        parts = target.split("|||")
        if len(parts) >= 2:
            proj_name = parts[0].strip()
            prompt = parts[1].strip()
            # Find matching project
            for p in projects:
                if proj_name.lower() in p["name"].lower():
                    return open_claude_in_project(p["path"], prompt)
            return {"success": False, "confirmation": f"Project '{proj_name}' not found, sir."}
        return {"success": False, "confirmation": "Invalid project prompt format."}

    elif action == "SCREEN":
        screen_info = capture_screen()
        return {"success": True, "confirmation": screen_info or "Screen captured."}

    return {"success": False, "confirmation": f"Unknown action: {action}"}
