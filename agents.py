"""
JARVIS Agent System — Autonomous agents that learn and share knowledge via Obsidian
Each agent has its own profile, memory, and learning loop.
"""

import os
import json
import time
import asyncio
import logging
from typing import Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("jarvis.agents")


@dataclass
class AgentConfig:
    name: str
    role: str  # e.g. "marketing", "research", "development", "analytics"
    description: str
    capabilities: list[str] = field(default_factory=list)
    system_prompt: str = ""
    auto_learn: bool = True  # automatically extract and store learnings
    share_knowledge: bool = True  # share discoveries with other agents
    schedule: str = ""  # cron-like schedule for autonomous tasks
    active: bool = True


@dataclass
class AgentTask:
    id: str
    agent_name: str
    task: str
    status: str = "pending"  # pending, running, completed, failed
    result: str = ""
    learnings: list[str] = field(default_factory=list)
    started_at: float = 0
    completed_at: float = 0


class Agent:
    """A single autonomous agent with memory and learning capability."""

    def __init__(self, config: AgentConfig, anthropic_client=None, obsidian_vault=None):
        self.config = config
        self.client = anthropic_client
        self.vault = obsidian_vault
        self.task_history: list[AgentTask] = []
        self._running = False

    async def execute_task(self, task_description: str) -> AgentTask:
        """Execute a task and extract learnings."""
        task = AgentTask(
            id=f"{self.config.name}_{int(time.time())}",
            agent_name=self.config.name,
            task=task_description,
            status="running",
            started_at=time.time()
        )

        try:
            # Build context from agent's knowledge base
            context = ""
            if self.vault and self.vault.available:
                # Get agent's past learnings
                memories = self.vault.get_agent_memories(self.config.name, limit=10)
                if memories:
                    context = "\n\nYOUR PAST LEARNINGS:\n"
                    for m in memories:
                        context += f"- {m.title}: {m.content[:200]}\n"

                # Get relevant knowledge from vault
                kb_context = self.vault.build_knowledge_context(task_description, limit=3)
                if kb_context:
                    context += f"\n\n{kb_context}"

            # Execute via Claude
            if self.client:
                system = f"""You are {self.config.name}, an AI agent specialized in {self.config.role}.
{self.config.description}

Your capabilities: {', '.join(self.config.capabilities)}

{self.config.system_prompt}

{context}

IMPORTANT: After completing the task, extract key learnings.
Format your response as:
RESULT: <your answer/output>
LEARNINGS:
- <learning 1>
- <learning 2>
"""

                resp = await self.client.messages.create(
                    model="claude-haiku-4-5-20251001",
                    max_tokens=1000,
                    system=system,
                    messages=[{"role": "user", "content": task_description}]
                )

                full_response = resp.content[0].text

                # Parse result and learnings
                if "LEARNINGS:" in full_response:
                    parts = full_response.split("LEARNINGS:")
                    task.result = parts[0].replace("RESULT:", "").strip()
                    learnings_text = parts[1].strip()
                    task.learnings = [
                        l.strip().lstrip("- ")
                        for l in learnings_text.split("\n")
                        if l.strip() and l.strip() != "-"
                    ]
                else:
                    task.result = full_response.replace("RESULT:", "").strip()

                task.status = "completed"
            else:
                task.result = "No AI client available"
                task.status = "failed"

        except Exception as e:
            logger.error(f"Agent {self.config.name} task failed: {e}")
            task.result = str(e)
            task.status = "failed"

        task.completed_at = time.time()
        self.task_history.append(task)

        # Store learnings in Obsidian
        if task.learnings and self.vault and self.vault.available and self.config.auto_learn:
            await self._store_learnings(task)

        # Log activity
        if self.vault and self.vault.available:
            self.vault.log_agent_activity(
                self.config.name,
                task_description[:80],
                task.result[:100],
                success=task.status == "completed"
            )

        return task

    async def _store_learnings(self, task: AgentTask):
        """Store task learnings in Obsidian vault."""
        if not self.vault or not self.vault.available:
            return

        content = f"""## Task
{task.task}

## Result Summary
{task.result[:500]}

## Key Learnings
"""
        for learning in task.learnings:
            content += f"- {learning}\n"

        self.vault.save_agent_memory(
            agent_name=self.config.name,
            memory_type="learning",
            content=content,
            metadata={
                "task_id": task.id,
                "duration": f"{task.completed_at - task.started_at:.1f}s",
                "learnings_count": len(task.learnings),
            }
        )

        # Also share with knowledge base if enabled
        if self.config.share_knowledge:
            for learning in task.learnings:
                self.vault.save_learning(
                    topic=f"{self.config.name} - {learning[:50]}",
                    content=learning,
                    source=self.config.name,
                    links=[self.config.name, task.task[:30]]
                )

    async def reflect(self) -> str:
        """Agent reflects on its accumulated knowledge and extracts patterns."""
        if not self.vault or not self.vault.available or not self.client:
            return "Reflection unavailable"

        memories = self.vault.get_agent_memories(self.config.name, limit=20)
        if len(memories) < 3:
            return "Not enough experience to reflect yet."

        memory_text = "\n".join(f"- {m.title}: {m.content[:200]}" for m in memories)

        resp = await self.client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=500,
            system=f"You are {self.config.name}. Review your past learnings and extract patterns, insights, and recommendations.",
            messages=[{"role": "user", "content": f"Review these learnings and extract meta-patterns:\n{memory_text}"}]
        )

        reflection = resp.content[0].text

        # Store reflection
        self.vault.save_agent_memory(
            agent_name=self.config.name,
            memory_type="facts",
            content=reflection,
            metadata={"type": "reflection", "memories_reviewed": len(memories)}
        )

        return reflection

    def get_status(self) -> dict:
        completed = [t for t in self.task_history if t.status == "completed"]
        failed = [t for t in self.task_history if t.status == "failed"]
        return {
            "name": self.config.name,
            "role": self.config.role,
            "active": self.config.active,
            "tasks_completed": len(completed),
            "tasks_failed": len(failed),
            "total_learnings": sum(len(t.learnings) for t in completed),
        }


class AgentOrchestrator:
    """Manages multiple agents and coordinates their work."""

    def __init__(self, anthropic_client=None, obsidian_vault=None):
        self.client = anthropic_client
        self.vault = obsidian_vault
        self.agents: dict[str, Agent] = {}
        self._load_default_agents()

    def _load_default_agents(self):
        """Initialize default agent profiles."""
        defaults = [
            AgentConfig(
                name="Researcher",
                role="research",
                description="Deep research agent. Analyzes topics, finds patterns, compiles insights.",
                capabilities=["web_search", "document_analysis", "summarization", "pattern_recognition"],
                system_prompt="You excel at thorough research. Always cite sources and note confidence levels.",
            ),
            AgentConfig(
                name="Strategist",
                role="strategy",
                description="Strategic planning agent. Evaluates options, identifies risks, recommends actions.",
                capabilities=["analysis", "planning", "risk_assessment", "decision_support"],
                system_prompt="You think in frameworks. Consider multiple perspectives. Be direct about tradeoffs.",
            ),
            AgentConfig(
                name="Writer",
                role="content",
                description="Content creation agent. Writes, edits, and refines text for various purposes.",
                capabilities=["writing", "editing", "formatting", "tone_adaptation"],
                system_prompt="You write clearly and persuasively. Match tone to audience. Be concise.",
            ),
            AgentConfig(
                name="Analyst",
                role="analytics",
                description="Data analysis agent. Interprets data, spots trends, generates reports.",
                capabilities=["data_analysis", "trend_detection", "reporting", "visualization_specs"],
                system_prompt="You focus on actionable insights. Numbers without context are useless.",
            ),
            AgentConfig(
                name="Developer",
                role="development",
                description="Development agent. Plans architecture, reviews code, suggests improvements.",
                capabilities=["architecture", "code_review", "debugging", "optimization"],
                system_prompt="You write clean, maintainable code. Prefer simplicity. Consider edge cases.",
            ),
        ]

        for config in defaults:
            self.agents[config.name.lower()] = Agent(config, self.client, self.vault)

    def register_agent(self, config: AgentConfig) -> Agent:
        """Register a new agent."""
        agent = Agent(config, self.client, self.vault)
        self.agents[config.name.lower()] = agent

        # Save profile to Obsidian
        if self.vault and self.vault.available:
            self.vault.update_agent_profile(config.name, {
                "Role": config.role,
                "Description": config.description,
                "Capabilities": config.capabilities,
                "Auto-learn": config.auto_learn,
                "Share Knowledge": config.share_knowledge,
            })

        return agent

    def get_agent(self, name: str) -> Optional[Agent]:
        return self.agents.get(name.lower())

    async def dispatch_task(self, task: str, agent_name: str = None) -> AgentTask:
        """Dispatch a task to the best agent, or a specific one."""
        if agent_name:
            agent = self.get_agent(agent_name)
            if not agent:
                return AgentTask(id="error", agent_name=agent_name, task=task,
                                 status="failed", result=f"Agent '{agent_name}' not found")
            return await agent.execute_task(task)

        # Auto-select best agent
        best = await self._select_agent(task)
        return await best.execute_task(task)

    async def _select_agent(self, task: str) -> Agent:
        """Use Claude to select the best agent for a task."""
        if self.client:
            try:
                agents_desc = "\n".join(
                    f"- {name}: {a.config.role} — {a.config.description}"
                    for name, a in self.agents.items() if a.config.active
                )
                resp = await self.client.messages.create(
                    model="claude-haiku-4-5-20251001",
                    max_tokens=50,
                    system=f"Select the best agent for this task. Available agents:\n{agents_desc}\nRespond with ONLY the agent name, nothing else.",
                    messages=[{"role": "user", "content": task}]
                )
                name = resp.content[0].text.strip().lower()
                if name in self.agents:
                    return self.agents[name]
            except Exception:
                pass

        # Fallback: keyword matching
        task_lower = task.lower()
        if any(w in task_lower for w in ["research", "find", "search", "look up"]):
            return self.agents.get("researcher", list(self.agents.values())[0])
        if any(w in task_lower for w in ["write", "draft", "compose", "create content"]):
            return self.agents.get("writer", list(self.agents.values())[0])
        if any(w in task_lower for w in ["analyze", "data", "numbers", "metrics"]):
            return self.agents.get("analyst", list(self.agents.values())[0])
        if any(w in task_lower for w in ["plan", "strategy", "decide", "evaluate"]):
            return self.agents.get("strategist", list(self.agents.values())[0])
        if any(w in task_lower for w in ["code", "build", "fix", "debug", "develop"]):
            return self.agents.get("developer", list(self.agents.values())[0])

        return list(self.agents.values())[0]

    async def broadcast_learning(self, learning: str, source_agent: str):
        """Share a learning across all agents via Obsidian."""
        if not self.vault or not self.vault.available:
            return

        self.vault.save_learning(
            topic=f"Shared Learning from {source_agent}",
            content=learning,
            source=source_agent,
            links=[a.config.name for a in self.agents.values() if a.config.name != source_agent]
        )

    def get_all_status(self) -> list[dict]:
        return [agent.get_status() for agent in self.agents.values()]

    async def daily_reflection(self) -> dict[str, str]:
        """All agents reflect on their learnings."""
        reflections = {}
        for name, agent in self.agents.items():
            if agent.config.active:
                try:
                    reflections[name] = await agent.reflect()
                except Exception as e:
                    reflections[name] = f"Reflection failed: {e}"
        return reflections
