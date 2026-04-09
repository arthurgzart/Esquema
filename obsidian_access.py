"""
JARVIS Obsidian Integration — Read/Write/Search Obsidian Vault
Treats Obsidian vault as filesystem (it's just Markdown files).
Supports: notes, daily notes, agent memory, knowledge base, templates.
"""

import os
import re
import json
import time
import glob
import logging
import asyncio
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional
from dataclasses import dataclass, field

logger = logging.getLogger("jarvis.obsidian")

try:
    import frontmatter
except ImportError:
    frontmatter = None

try:
    import aiofiles
except ImportError:
    aiofiles = None


@dataclass
class ObsidianNote:
    title: str
    content: str
    path: str
    folder: str
    tags: list[str] = field(default_factory=list)
    frontmatter: dict = field(default_factory=dict)
    modified: float = 0.0
    created: float = 0.0


class ObsidianVault:
    """Full Obsidian vault integration for JARVIS."""

    def __init__(self):
        self.vault_path = os.getenv("OBSIDIAN_VAULT_PATH", "")
        self.daily_folder = os.getenv("OBSIDIAN_DAILY_NOTES_FOLDER", "Daily Notes")
        self.templates_folder = os.getenv("OBSIDIAN_TEMPLATES_FOLDER", "Templates")
        self.agents_folder = os.getenv("OBSIDIAN_AGENTS_FOLDER", "JARVIS/Agents")
        self.memory_folder = os.getenv("OBSIDIAN_MEMORY_FOLDER", "JARVIS/Memory")
        self._cache: dict[str, ObsidianNote] = {}
        self._cache_time: float = 0
        self._cache_ttl: float = 30.0  # refresh every 30s
        self._initialized = False

    @property
    def available(self) -> bool:
        return bool(self.vault_path) and Path(self.vault_path).is_dir()

    def _vault(self, *parts) -> Path:
        return Path(self.vault_path).joinpath(*parts)

    def _ensure_folders(self):
        """Create JARVIS folders in vault if they don't exist."""
        if not self.available:
            return
        for folder in [self.agents_folder, self.memory_folder,
                       self.daily_folder, f"{self.agents_folder}/Logs",
                       f"{self.memory_folder}/Facts",
                       f"{self.memory_folder}/Conversations",
                       f"{self.memory_folder}/Learning"]:
            self._vault(folder).mkdir(parents=True, exist_ok=True)
        self._initialized = True

    def initialize(self):
        if not self.available:
            logger.warning(f"Obsidian vault not found at: {self.vault_path}")
            return False
        self._ensure_folders()
        logger.info(f"Obsidian vault connected: {self.vault_path}")
        return True

    # ── Reading ──

    def _parse_note(self, filepath: Path) -> ObsidianNote:
        """Parse a markdown file into an ObsidianNote."""
        try:
            raw = filepath.read_text(encoding="utf-8", errors="replace")
            stat = filepath.stat()
            tags = re.findall(r'#([a-zA-Z0-9_/-]+)', raw)
            fm_data = {}
            body = raw

            if frontmatter and raw.startswith("---"):
                try:
                    post = frontmatter.loads(raw)
                    fm_data = dict(post.metadata) if post.metadata else {}
                    body = post.content
                    if isinstance(fm_data.get("tags"), list):
                        tags.extend(fm_data["tags"])
                except Exception:
                    pass

            rel_path = str(filepath.relative_to(self.vault_path))
            folder = str(filepath.parent.relative_to(self.vault_path))

            return ObsidianNote(
                title=filepath.stem,
                content=body,
                path=rel_path,
                folder=folder if folder != "." else "",
                tags=list(set(tags)),
                frontmatter=fm_data,
                modified=stat.st_mtime,
                created=stat.st_ctime
            )
        except Exception as e:
            logger.error(f"Error parsing {filepath}: {e}")
            return ObsidianNote(
                title=filepath.stem, content="", path=str(filepath),
                folder="", tags=[]
            )

    def read_note(self, title_or_path: str) -> Optional[ObsidianNote]:
        """Read a specific note by title or relative path."""
        if not self.available:
            return None

        # Try direct path first
        if title_or_path.endswith(".md"):
            fp = self._vault(title_or_path)
            if fp.exists():
                return self._parse_note(fp)

        # Search by title
        for md_file in self._vault().rglob("*.md"):
            if md_file.stem.lower() == title_or_path.lower():
                return self._parse_note(md_file)

        # Partial match
        for md_file in self._vault().rglob("*.md"):
            if title_or_path.lower() in md_file.stem.lower():
                return self._parse_note(md_file)

        return None

    def get_recent_notes(self, count: int = 10, folder: str = None) -> list[ObsidianNote]:
        """Get most recently modified notes."""
        if not self.available:
            return []
        search_path = self._vault(folder) if folder else self._vault()
        files = sorted(search_path.rglob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)
        return [self._parse_note(f) for f in files[:count]]

    def search_notes(self, query: str, limit: int = 10, folder: str = None) -> list[ObsidianNote]:
        """Full-text search across vault notes."""
        if not self.available:
            return []
        query_lower = query.lower()
        words = query_lower.split()
        results = []
        search_path = self._vault(folder) if folder else self._vault()

        for md_file in search_path.rglob("*.md"):
            try:
                content = md_file.read_text(encoding="utf-8", errors="replace").lower()
                title = md_file.stem.lower()
                # Score: title matches worth more
                score = sum(3 for w in words if w in title)
                score += sum(1 for w in words if w in content)
                if score > 0:
                    results.append((score, md_file))
            except Exception:
                continue

        results.sort(key=lambda x: x[0], reverse=True)
        return [self._parse_note(f) for _, f in results[:limit]]

    def search_by_tag(self, tag: str, limit: int = 10) -> list[ObsidianNote]:
        """Find all notes with a specific tag."""
        if not self.available:
            return []
        tag_clean = tag.lstrip("#")
        results = []
        for md_file in self._vault().rglob("*.md"):
            try:
                content = md_file.read_text(encoding="utf-8", errors="replace")
                if f"#{tag_clean}" in content:
                    results.append(self._parse_note(md_file))
                    if len(results) >= limit:
                        break
            except Exception:
                continue
        return results

    def get_folders(self) -> list[str]:
        """List all folders in vault."""
        if not self.available:
            return []
        folders = set()
        for p in self._vault().rglob("*"):
            if p.is_dir() and not p.name.startswith("."):
                folders.add(str(p.relative_to(self.vault_path)))
        return sorted(folders)

    # ── Writing ──

    def create_note(self, title: str, content: str, folder: str = "",
                    tags: list[str] = None, template: str = None) -> Optional[str]:
        """Create a new note in the vault."""
        if not self.available:
            return None

        target_folder = self._vault(folder) if folder else self._vault()
        target_folder.mkdir(parents=True, exist_ok=True)

        filename = self._safe_filename(title)
        filepath = target_folder / f"{filename}.md"

        # Avoid overwriting
        if filepath.exists():
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filepath = target_folder / f"{filename}_{ts}.md"

        # Build content
        parts = []

        # Frontmatter
        fm = {"created": datetime.now().isoformat(), "tags": tags or []}
        parts.append("---")
        for k, v in fm.items():
            if isinstance(v, list):
                parts.append(f"{k}:")
                for item in v:
                    parts.append(f"  - {item}")
            else:
                parts.append(f"{k}: {v}")
        parts.append("---\n")

        # Template content
        if template:
            tpl_path = self._vault(self.templates_folder, f"{template}.md")
            if tpl_path.exists():
                tpl_content = tpl_path.read_text(encoding="utf-8")
                tpl_content = tpl_content.replace("{{title}}", title)
                tpl_content = tpl_content.replace("{{date}}", datetime.now().strftime("%Y-%m-%d"))
                parts.append(tpl_content)

        parts.append(content)

        filepath.write_text("\n".join(parts), encoding="utf-8")
        rel_path = str(filepath.relative_to(self.vault_path))
        logger.info(f"Obsidian note created: {rel_path}")
        return rel_path

    def append_to_note(self, title_or_path: str, content: str, section: str = None) -> bool:
        """Append content to an existing note, optionally under a specific section."""
        if not self.available:
            return False

        note = self.read_note(title_or_path)
        if not note:
            return False

        filepath = self._vault(note.path)
        existing = filepath.read_text(encoding="utf-8", errors="replace")

        if section:
            # Find section header and append after it
            pattern = rf'(#{1,6}\s+{re.escape(section)}.*?\n)'
            match = re.search(pattern, existing)
            if match:
                insert_pos = match.end()
                new_content = existing[:insert_pos] + content + "\n" + existing[insert_pos:]
            else:
                new_content = existing + f"\n\n## {section}\n{content}\n"
        else:
            new_content = existing + "\n" + content + "\n"

        filepath.write_text(new_content, encoding="utf-8")
        return True

    def update_note(self, title_or_path: str, new_content: str) -> bool:
        """Replace entire note content (preserves frontmatter)."""
        if not self.available:
            return False

        note = self.read_note(title_or_path)
        if not note:
            return False

        filepath = self._vault(note.path)
        raw = filepath.read_text(encoding="utf-8", errors="replace")

        # Preserve frontmatter
        if raw.startswith("---"):
            end = raw.find("---", 3)
            if end > 0:
                fm_block = raw[:end + 3]
                final = fm_block + "\n\n" + new_content
            else:
                final = new_content
        else:
            final = new_content

        filepath.write_text(final, encoding="utf-8")
        return True

    # ── Daily Notes ──

    def get_daily_note(self, date: datetime = None) -> Optional[ObsidianNote]:
        """Get or read today's daily note."""
        date = date or datetime.now()
        filename = date.strftime("%Y-%m-%d")
        path = f"{self.daily_folder}/{filename}.md"
        return self.read_note(path)

    def create_daily_note(self, date: datetime = None, content: str = "") -> str:
        """Create today's daily note with template."""
        date = date or datetime.now()
        filename = date.strftime("%Y-%m-%d")
        day_name = date.strftime("%A")

        daily_content = f"""# {day_name}, {date.strftime('%B %d, %Y')}

## Morning Briefing
{content if content else '_Awaiting briefing from JARVIS..._'}

## Tasks
- [ ] 

## Notes


## End of Day Review

"""
        return self.create_note(
            title=filename,
            content=daily_content,
            folder=self.daily_folder,
            tags=["daily", day_name.lower()]
        )

    def append_to_daily(self, content: str, section: str = "Notes", date: datetime = None) -> bool:
        """Append content to today's daily note under a section."""
        date = date or datetime.now()
        filename = date.strftime("%Y-%m-%d")
        path = f"{self.daily_folder}/{filename}.md"

        # Create if doesn't exist
        if not self._vault(path).exists():
            self.create_daily_note(date)

        return self.append_to_note(path, content, section=section)

    # ── Agent Memory System ──

    def save_agent_memory(self, agent_name: str, memory_type: str,
                          content: str, metadata: dict = None) -> str:
        """Save learning/memory from an agent to Obsidian."""
        if not self.available:
            return ""

        folder = f"{self.memory_folder}/{memory_type.title()}"
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        title = f"{agent_name}_{timestamp}"

        meta_str = ""
        if metadata:
            meta_str = "\n### Metadata\n"
            for k, v in metadata.items():
                meta_str = meta_str + f"- **{k}**: {v}\n"

        note_content = f"""# {agent_name} — {memory_type.title()}
_Recorded: {datetime.now().strftime('%Y-%m-%d %H:%M')}_

## Content
{content}
{meta_str}
## Links
- [[{agent_name}]]
- [[Agent Index]]
"""
        return self.create_note(
            title=title,
            content=note_content,
            folder=folder,
            tags=["agent", agent_name.lower(), memory_type]
        )

    def get_agent_memories(self, agent_name: str, memory_type: str = None,
                           limit: int = 20) -> list[ObsidianNote]:
        """Retrieve agent memories, optionally filtered by type."""
        if not self.available:
            return []
        folder = f"{self.memory_folder}/{memory_type.title()}" if memory_type else self.memory_folder
        results = []
        search_path = self._vault(folder)
        if not search_path.exists():
            return []

        for md_file in sorted(search_path.rglob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True):
            if agent_name.lower() in md_file.stem.lower():
                results.append(self._parse_note(md_file))
                if len(results) >= limit:
                    break
        return results

    def update_agent_profile(self, agent_name: str, profile_data: dict) -> str:
        """Create or update an agent's profile note."""
        if not self.available:
            return ""

        profile_path = f"{self.agents_folder}/{agent_name}.md"
        existing = self.read_note(profile_path)

        content = f"""# Agent: {agent_name}
_Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M')}_

## Configuration
"""
        for k, v in profile_data.items():
            if isinstance(v, list):
                content += f"\n### {k}\n"
                for item in v:
                    content += f"- {item}\n"
            elif isinstance(v, dict):
                content += f"\n### {k}\n"
                for sk, sv in v.items():
                    content += f"- **{sk}**: {sv}\n"
            else:
                content += f"- **{k}**: {v}\n"

        content += f"""
## Memory Index
Recent memories from this agent are stored in [[{self.memory_folder}]]

## Activity Log
"""

        if existing:
            self.update_note(profile_path, content)
            return profile_path
        else:
            return self.create_note(
                title=agent_name,
                content=content,
                folder=self.agents_folder,
                tags=["agent", "profile", agent_name.lower()]
            )

    def log_agent_activity(self, agent_name: str, action: str, result: str = "",
                           success: bool = True) -> bool:
        """Append activity log to agent's profile."""
        if not self.available:
            return False

        timestamp = datetime.now().strftime("%H:%M")
        status = "✅" if success else "❌"
        entry = f"- `{timestamp}` {status} **{action}** — {result}\n"

        profile_path = f"{self.agents_folder}/{agent_name}.md"
        if not self._vault(profile_path).exists():
            self.update_agent_profile(agent_name, {"status": "active"})

        return self.append_to_note(profile_path, entry, section="Activity Log")

    # ── Knowledge Base ──

    def save_learning(self, topic: str, content: str, source: str = "jarvis",
                      links: list[str] = None) -> str:
        """Save a learned fact or insight to the knowledge base."""
        if not self.available:
            return ""

        links_section = ""
        if links:
            links_section = "\n## Related\n" + "\n".join(f"- [[{l}]]" for l in links)

        note_content = f"""# {topic}
_Source: {source} | Learned: {datetime.now().strftime('%Y-%m-%d %H:%M')}_

{content}
{links_section}
"""
        return self.create_note(
            title=topic,
            content=note_content,
            folder=f"{self.memory_folder}/Learning",
            tags=["learning", source]
        )

    def build_knowledge_context(self, query: str, limit: int = 5) -> str:
        """Build context string from relevant Obsidian notes for LLM."""
        if not self.available:
            return ""

        notes = self.search_notes(query, limit=limit)
        if not notes:
            return ""

        parts = ["OBSIDIAN KNOWLEDGE BASE:"]
        for note in notes:
            preview = note.content[:300].replace("\n", " ")
            tags_str = ", ".join(f"#{t}" for t in note.tags[:5])
            parts.append(f"  [{note.folder}] {note.title}: {preview}")
            if tags_str:
                parts.append(f"    Tags: {tags_str}")

        return "\n".join(parts)

    # ── Formatting for Voice ──

    def format_notes_for_voice(self, notes: list[ObsidianNote]) -> str:
        if not notes:
            return "Nenhuma nota encontrada no vault, senhor."
        if len(notes) == 1:
            return f"Encontrei uma nota: {notes[0].title}, na pasta {notes[0].folder or 'raiz'}."
        folders = set(n.folder for n in notes if n.folder)
        msg = f"Encontrei {len(notes)} notas"
        if folders:
            msg += f" em {len(folders)} pastas"
        msg += f". Mais recente: {notes[0].title}."
        return msg

    def format_note_content_for_voice(self, note: ObsidianNote, max_chars: int = 500) -> str:
        if not note:
            return "Não encontrei essa nota, senhor."
        content = note.content.strip()
        content = re.sub(r'#{1,6}\s+', '', content)
        content = re.sub(r'\*\*(.+?)\*\*', r'\1', content)
        content = re.sub(r'\*(.+?)\*', r'\1', content)
        content = re.sub(r'- \[[ x]\] ', '', content)
        content = re.sub(r'- ', '', content)
        content = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', content)
        content = re.sub(r'\[\[(.+?)\]\]', r'\1', content)
        if len(content) > max_chars:
            content = content[:max_chars] + "... devo continuar, senhor?"
        return f"Nota {note.title}: {content}"

    # ── Utilities ──

    def _safe_filename(self, title: str) -> str:
        safe = re.sub(r'[<>:"/\\|?*]', '', title)
        safe = safe.strip(". ")
        return safe[:100] if safe else "untitled"

    def get_vault_stats(self) -> dict:
        """Get vault statistics."""
        if not self.available:
            return {"available": False}

        total = 0
        folders = set()
        tags = set()
        for md_file in self._vault().rglob("*.md"):
            total += 1
            folders.add(str(md_file.parent.relative_to(self.vault_path)))
            try:
                content = md_file.read_text(encoding="utf-8", errors="replace")[:1000]
                tags.update(re.findall(r'#([a-zA-Z0-9_/-]+)', content))
            except Exception:
                pass

        return {
            "available": True,
            "vault_path": self.vault_path,
            "total_notes": total,
            "total_folders": len(folders),
            "unique_tags": len(tags),
            "agents_folder": self.agents_folder,
            "memory_folder": self.memory_folder,
        }


# Singleton instance
vault = ObsidianVault()
