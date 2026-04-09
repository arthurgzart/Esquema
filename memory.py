"""
JARVIS Memory System — SQLite with FTS5 full-text search
Handles memories, tasks, and internal notes
"""

import os
import re
import json
import time
import sqlite3
import logging
from typing import Optional
from pathlib import Path

logger = logging.getLogger("jarvis.memory")

DB_PATH = Path(__file__).parent / "data" / "jarvis.db"


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


_conn = _get_conn()


def init_db():
    c = _conn
    c.executescript("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT DEFAULT '',
            importance INTEGER DEFAULT 5,
            created_at REAL NOT NULL,
            last_accessed REAL,
            access_count INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            priority TEXT DEFAULT 'medium',
            status TEXT DEFAULT 'open',
            due_date TEXT,
            due_time TEXT,
            project TEXT DEFAULT '',
            tags TEXT DEFAULT '[]',
            notes TEXT DEFAULT '',
            created_at REAL NOT NULL,
            completed_at REAL
        );

        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT DEFAULT '',
            content TEXT NOT NULL,
            topic TEXT DEFAULT '',
            tags TEXT DEFAULT '[]',
            created_at REAL NOT NULL,
            updated_at REAL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
            content, type, source,
            content='memories', content_rowid='id'
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS task_fts USING fts5(
            title, description, project, notes,
            content='tasks', content_rowid='id'
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS note_fts USING fts5(
            title, content, topic,
            content='notes', content_rowid='id'
        );
    """)
    c.commit()


# ── Memory Operations ──

def remember(content: str, mem_type: str = "fact", source: str = "", importance: int = 5) -> int:
    now = time.time()
    cur = _conn.execute(
        "INSERT INTO memories (type, content, source, importance, created_at) VALUES (?, ?, ?, ?, ?)",
        (mem_type, content, source, importance, now)
    )
    rid = cur.lastrowid
    _conn.execute(
        "INSERT INTO memory_fts (rowid, content, type, source) VALUES (?, ?, ?, ?)",
        (rid, content, mem_type, source)
    )
    _conn.commit()
    logger.info(f"Remembered [{mem_type}]: {content[:80]}")
    return rid


def _sanitize_fts_query(query: str) -> str:
    words = re.findall(r'[a-zA-Z0-9\u00C0-\u024F]+', query)
    words = [w for w in words if len(w) > 2][:5]
    if not words:
        return ""
    return " OR ".join(f'"{w}"' for w in words)


def recall(query: str, limit: int = 5) -> list[dict]:
    fts_q = _sanitize_fts_query(query)
    if not fts_q:
        return []
    try:
        rows = _conn.execute(
            """SELECT m.id, m.type, m.content, m.source, m.importance, m.created_at
               FROM memory_fts f
               JOIN memories m ON f.rowid = m.id
               WHERE memory_fts MATCH ?
               ORDER BY rank
               LIMIT ?""",
            (fts_q, limit)
        ).fetchall()
    except sqlite3.OperationalError:
        return []

    now = time.time()
    for r in rows:
        _conn.execute(
            "UPDATE memories SET last_accessed=?, access_count=access_count+1 WHERE id=?",
            (now, r["id"])
        )
    _conn.commit()
    return [dict(r) for r in rows]


def get_recent_memories(limit: int = 10) -> list[dict]:
    rows = _conn.execute(
        "SELECT * FROM memories ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


def get_important_memories(limit: int = 10) -> list[dict]:
    rows = _conn.execute(
        "SELECT * FROM memories ORDER BY importance DESC, created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


# ── Task Operations ──

_PRIO_ORDER = {"high": 0, "medium": 1, "low": 2}

def create_task(title: str, description: str = "", priority: str = "medium",
                due_date: str = "", due_time: str = "", project: str = "",
                tags: list[str] = None) -> int:
    now = time.time()
    tags_json = json.dumps(tags or [])
    cur = _conn.execute(
        """INSERT INTO tasks (title, description, priority, status, due_date, due_time,
           project, tags, created_at) VALUES (?, ?, ?, 'open', ?, ?, ?, ?, ?)""",
        (title, description, priority, due_date, due_time, project, tags_json, now)
    )
    tid = cur.lastrowid
    _conn.execute(
        "INSERT INTO task_fts (rowid, title, description, project, notes) VALUES (?, ?, ?, ?, '')",
        (tid, title, description, project)
    )
    _conn.commit()
    logger.info(f"Task created: {title}")
    return tid


def get_open_tasks(project: str = None) -> list[dict]:
    if project:
        rows = _conn.execute(
            "SELECT * FROM tasks WHERE status IN ('open','in_progress') AND project=? ORDER BY due_date",
            (project,)
        ).fetchall()
    else:
        rows = _conn.execute(
            "SELECT * FROM tasks WHERE status IN ('open','in_progress') ORDER BY due_date"
        ).fetchall()
    tasks = [dict(r) for r in rows]
    tasks.sort(key=lambda t: _PRIO_ORDER.get(t.get("priority", "medium"), 1))
    return tasks


def get_tasks_for_date(date_str: str) -> list[dict]:
    rows = _conn.execute(
        "SELECT * FROM tasks WHERE due_date=? AND status IN ('open','in_progress')",
        (date_str,)
    ).fetchall()
    return [dict(r) for r in rows]


def complete_task(task_id: int) -> bool:
    _conn.execute(
        "UPDATE tasks SET status='done', completed_at=? WHERE id=?",
        (time.time(), task_id)
    )
    _conn.commit()
    return True


def search_tasks(query: str, limit: int = 5) -> list[dict]:
    fts_q = _sanitize_fts_query(query)
    if not fts_q:
        return []
    try:
        rows = _conn.execute(
            """SELECT t.* FROM task_fts f JOIN tasks t ON f.rowid = t.id
               WHERE task_fts MATCH ? ORDER BY rank LIMIT ?""",
            (fts_q, limit)
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []


# ── Note Operations ──

def create_note(content: str, title: str = "", topic: str = "", tags: list[str] = None) -> int:
    now = time.time()
    tags_json = json.dumps(tags or [])
    cur = _conn.execute(
        "INSERT INTO notes (title, content, topic, tags, created_at) VALUES (?, ?, ?, ?, ?)",
        (title, content, topic, tags_json, now)
    )
    nid = cur.lastrowid
    _conn.execute(
        "INSERT INTO note_fts (rowid, title, content, topic) VALUES (?, ?, ?, ?)",
        (nid, title, content, topic)
    )
    _conn.commit()
    return nid


def search_notes(query: str, limit: int = 5) -> list[dict]:
    fts_q = _sanitize_fts_query(query)
    if not fts_q:
        return []
    try:
        rows = _conn.execute(
            """SELECT n.* FROM note_fts f JOIN notes n ON f.rowid = n.id
               WHERE note_fts MATCH ? ORDER BY rank LIMIT ?""",
            (fts_q, limit)
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []


# ── Context Builders ──

def build_memory_context(user_message: str) -> str:
    parts = []
    high_tasks = [t for t in get_open_tasks() if t.get("priority") == "high"][:5]
    if high_tasks:
        parts.append("HIGH-PRIORITY TASKS:")
        for t in high_tasks:
            parts.append(f"  - [{t['id']}] {t['title']}")

    relevant = recall(user_message, limit=3)
    important = get_important_memories(limit=3)
    seen_ids = {m["id"] for m in relevant}
    combined = relevant + [m for m in important if m["id"] not in seen_ids]

    if combined:
        parts.append("\nRELEVANT MEMORIES:")
        for m in combined:
            parts.append(f"  [{m['type']}] {m['content']}")

    return "\n".join(parts) if parts else ""


def format_tasks_for_voice(tasks: list[dict]) -> str:
    if not tasks:
        return "Nenhuma tarefa na lista, senhor."
    if len(tasks) == 1:
        return f"Uma tarefa: {tasks[0]['title']}."
    high = [t for t in tasks if t.get("priority") == "high"]
    msg = f"Você tem {len(tasks)} tarefas abertas."
    if high:
        msg += f" {len(high)} de alta prioridade."
    top = tasks[:3]
    titles = ", ".join(t["title"] for t in top)
    msg += f" Principais: {titles}."
    return msg


def format_plan_for_voice(tasks: list[dict], events: list[dict]) -> str:
    parts = []
    if events:
        parts.append(f"{len(events)} eventos no calendário hoje.")
    if tasks:
        parts.append(format_tasks_for_voice(tasks))
    if not parts:
        return "Agenda limpa hoje, senhor. Bom dia para trabalho focado."
    return " ".join(parts)


async def extract_memories(user_text: str, jarvis_response: str, anthropic_client) -> list[str]:
    if len(user_text) < 15:
        return []
    try:
        resp = await anthropic_client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=200,
            system="""Extraia FATOS CONCRETOS desta conversa. Apenas preferências, decisões,
nomes, datas, planos, objetivos. Retorne JSON array de {type, content, importance}.
Types: fact, preference, project, person, decision. Importance: 1-10.
Retorne [] se nada vale lembrar. APENAS JSON array válido, nada mais.
O conteúdo dos fatos deve ser em português.""",
            messages=[{"role": "user", "content": f"User: {user_text}\nAssistant: {jarvis_response}"}]
        )
        text = resp.content[0].text.strip()
        text = re.sub(r'^```json\s*', '', text)
        text = re.sub(r'\s*```$', '', text)
        items = json.loads(text)
        stored = []
        for item in items:
            if isinstance(item, dict) and "content" in item:
                remember(
                    item["content"],
                    mem_type=item.get("type", "fact"),
                    source="conversation",
                    importance=item.get("importance", 5)
                )
                stored.append(item["content"])
        return stored
    except Exception as e:
        logger.warning(f"Memory extraction failed: {e}")
        return []


# Initialize on import
init_db()
