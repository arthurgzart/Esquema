"""
JARVIS Task Planner — Interactive planning for build/fix/research tasks
"""

import re
import logging
from typing import Optional
from dataclasses import dataclass, field

logger = logging.getLogger("jarvis.planner")

BYPASS_PHRASES = {
    "just do it", "figure it out", "just go", "skip planning",
    "don't ask", "stop asking", "wing it", "surprise me", "do your thing"
}

QUESTION_MAPS = {
    "build": [
        {"key": "project", "question": "Any specific project name in mind?", "default": "auto-generated"},
        {"key": "tech_stack", "question": "Tech stack preference?", "default": "React + Tailwind CSS"},
        {"key": "details", "question": "Any specific features or requirements?", "default": ""},
    ],
    "fix": [
        {"key": "project", "question": "Which project?", "default": ""},
        {"key": "error", "question": "What error are you seeing?", "default": ""},
        {"key": "expected", "question": "What should it do instead?", "default": ""},
    ],
    "research": [
        {"key": "depth", "question": "Quick overview or deep dive?", "default": "quick overview"},
        {"key": "sources", "question": "Any preferred sources?", "default": "any"},
        {"key": "format", "question": "Output format preference?", "default": "summary"},
    ],
    "refactor": [
        {"key": "project", "question": "Which project?", "default": ""},
        {"key": "target", "question": "Which file or module?", "default": ""},
        {"key": "goal", "question": "Goal of the refactor?", "default": "readability"},
    ],
}

SMART_DEFAULTS = {
    "build": {"tech_stack": "React + Tailwind CSS", "project": "auto"},
    "fix": {"approach": "diagnose in-place"},
    "research": {"depth": "comprehensive summary"},
    "refactor": {"goal": "readability"},
}


@dataclass
class TaskPlan:
    task_type: str = ""
    original_prompt: str = ""
    answers: dict = field(default_factory=dict)
    questions: list[dict] = field(default_factory=list)
    current_q: int = 0
    confirmed: bool = False
    bypassed: bool = False


class TaskPlanner:
    """Interactive task planning with smart defaults."""

    def __init__(self, anthropic_client=None):
        self.client = anthropic_client
        self.active_plan: Optional[TaskPlan] = None

    async def start_planning(self, prompt: str) -> str:
        """Start planning a new task. Returns first question or skip message."""
        # Check bypass
        if any(phrase in prompt.lower() for phrase in BYPASS_PHRASES):
            self.active_plan = TaskPlan(
                task_type="build",
                original_prompt=prompt,
                bypassed=True,
                confirmed=True,
                answers=SMART_DEFAULTS.get("build", {})
            )
            return None  # No questions, go straight to execution

        # Classify task type
        task_type = await self._classify_task(prompt)

        self.active_plan = TaskPlan(
            task_type=task_type,
            original_prompt=prompt,
            questions=QUESTION_MAPS.get(task_type, QUESTION_MAPS["build"]),
        )

        # Return first question
        if self.active_plan.questions:
            q = self.active_plan.questions[0]
            default_hint = f" (default: {q['default']})" if q['default'] else ""
            return f"{q['question']}{default_hint}"

        return None

    def process_answer(self, answer: str) -> Optional[str]:
        """Process an answer and return next question or None if done."""
        if not self.active_plan or self.active_plan.confirmed:
            return None

        plan = self.active_plan

        # Store answer (or use default if skip-like)
        if plan.current_q < len(plan.questions):
            q = plan.questions[plan.current_q]
            if answer.lower() in ("skip", "default", "next", ""):
                plan.answers[q["key"]] = q["default"]
            else:
                plan.answers[q["key"]] = answer
            plan.current_q += 1

        # Next question or confirm
        if plan.current_q < len(plan.questions):
            q = plan.questions[plan.current_q]
            default_hint = f" (default: {q['default']})" if q['default'] else ""
            return f"{q['question']}{default_hint}"

        # All questions answered — confirm
        summary = self._build_summary()
        return f"Here's the plan: {summary} — Shall I proceed, sir?"

    def handle_confirmation(self, response: str) -> Optional[str]:
        """Handle yes/no/modify confirmation."""
        if not self.active_plan:
            return None

        resp = response.lower().strip()

        if resp in ("yes", "yeah", "yep", "sure", "go", "do it", "proceed", "confirmed"):
            self.active_plan.confirmed = True
            return None  # Ready to execute
        elif resp in ("no", "nah", "cancel", "stop", "nevermind"):
            self.active_plan = None
            return "Understood, sir. Plan cancelled."
        else:
            return "Would you like me to proceed with the plan, or cancel?"

    def build_prompt(self) -> str:
        """Build the final prompt for Claude Code."""
        if not self.active_plan:
            return ""

        plan = self.active_plan
        parts = [plan.original_prompt]

        if plan.answers:
            parts.append("\n\nSpecifications:")
            for k, v in plan.answers.items():
                if v:
                    parts.append(f"- {k}: {v}")

        defaults = SMART_DEFAULTS.get(plan.task_type, {})
        for k, v in defaults.items():
            if k not in plan.answers:
                parts.append(f"- {k}: {v}")

        return "\n".join(parts)

    def _build_summary(self) -> str:
        if not self.active_plan:
            return ""
        plan = self.active_plan
        parts = [f"{plan.task_type.title()} task"]
        for k, v in plan.answers.items():
            if v:
                parts.append(f"{k}: {v}")
        return ", ".join(parts)

    async def _classify_task(self, prompt: str) -> str:
        """Classify task type using Haiku or keyword fallback."""
        if self.client:
            try:
                resp = await self.client.messages.create(
                    model="claude-haiku-4-5-20251001",
                    max_tokens=20,
                    system="Classify this task as: build, fix, research, or refactor. Reply with ONLY the type.",
                    messages=[{"role": "user", "content": prompt}]
                )
                result = resp.content[0].text.strip().lower()
                if result in QUESTION_MAPS:
                    return result
            except Exception:
                pass

        # Keyword fallback
        prompt_lower = prompt.lower()
        if any(w in prompt_lower for w in ["build", "create", "make", "new"]):
            return "build"
        if any(w in prompt_lower for w in ["fix", "bug", "error", "broken"]):
            return "fix"
        if any(w in prompt_lower for w in ["research", "find", "search", "look"]):
            return "research"
        if any(w in prompt_lower for w in ["refactor", "clean", "improve", "optimize"]):
            return "refactor"
        return "build"
