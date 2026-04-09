"""
JARVIS Work Mode — Persistent Claude Code sessions (Windows)
"""

import os
import json
import time
import asyncio
import logging
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger("jarvis.work")

SESSION_FILE = Path(__file__).parent / "data" / "active_session.json"


class WorkSession:
    """Manages a persistent Claude Code session."""

    def __init__(self):
        self.working_dir: str = ""
        self.project_name: str = ""
        self.message_count: int = 0
        self.active: bool = False
        self._process: Optional[subprocess.Popen] = None

    def start(self, working_dir: str, project_name: str) -> bool:
        try:
            self.working_dir = working_dir
            self.project_name = project_name
            self.message_count = 0
            self.active = True
            self._save_state()
            logger.info(f"Work session started: {project_name} in {working_dir}")
            return True
        except Exception as e:
            logger.error(f"Session start failed: {e}")
            return False

    async def send(self, user_text: str) -> str:
        """Send a message to Claude Code and get response."""
        if not self.active:
            return "No active session, sir."

        try:
            # Find claude executable
            claude_path = self._find_claude()
            if not claude_path:
                return "Claude Code not found. Please install it first."

            cmd = [claude_path, "-p", "--output-format", "text",
                   "--dangerously-skip-permissions"]

            if self.message_count > 0:
                cmd.append("--continue")

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=self.working_dir
            )

            stdout, stderr = await asyncio.wait_for(
                proc.communicate(input=user_text.encode()),
                timeout=300
            )

            self.message_count += 1
            self._save_state()

            return stdout.decode("utf-8", errors="replace").strip() or stderr.decode("utf-8", errors="replace").strip()

        except asyncio.TimeoutError:
            return "Claude Code is taking too long... shall I try again, sir?"
        except Exception as e:
            logger.error(f"Send failed: {e}")
            return f"Something went wrong: {e}"

    def stop(self):
        self.active = False
        self._process = None
        self.message_count = 0
        self._save_state()
        logger.info("Work session ended")

    def restore(self) -> bool:
        try:
            if SESSION_FILE.exists():
                data = json.loads(SESSION_FILE.read_text())
                self.working_dir = data.get("working_dir", "")
                self.project_name = data.get("project_name", "")
                self.message_count = data.get("message_count", 0)
                self.active = data.get("active", False)
                return self.active
        except Exception:
            pass
        return False

    def _save_state(self):
        SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        SESSION_FILE.write_text(json.dumps({
            "working_dir": self.working_dir,
            "project_name": self.project_name,
            "message_count": self.message_count,
            "active": self.active,
        }))

    def _find_claude(self) -> Optional[str]:
        """Find Claude Code executable on Windows."""
        # npm global
        npm_global = Path(os.path.expandvars(r"%APPDATA%\npm\claude.cmd"))
        if npm_global.exists():
            return str(npm_global)
        # Local node_modules
        local = Path("node_modules/.bin/claude.cmd")
        if local.exists():
            return str(local)
        # PATH
        import shutil
        found = shutil.which("claude")
        return found


def is_casual_question(text: str) -> bool:
    """Detect casual chat that shouldn't go to Claude Code."""
    text_lower = text.lower().strip()
    casual = [
        "hello", "hi", "hey", "good morning", "good evening", "good night",
        "how are you", "what time", "what's the time", "what day",
        "thanks", "thank you", "ok", "okay", "sure", "yes", "no",
        "cool", "nice", "great", "bye", "goodbye",
    ]
    if text_lower in casual or len(text_lower.split()) <= 3:
        return True
    if any(text_lower.startswith(c) for c in casual):
        return True
    return False
