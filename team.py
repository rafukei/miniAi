"""
Config-driven AgentScope coding team pipeline.

Usage:
    python3 team.py "<task>" [workdir] [config_path]

Defaults:
    workdir:     from AGENT.md defaults.workdir
    config_path: ./AGENT.md
"""

from __future__ import annotations

import json
import os
import re
import asyncio
from pathlib import Path
from typing import Dict, Any, Tuple

import yaml
from dotenv import load_dotenv

import agentscope as _as
from agentscope import agent as _agents
from agentscope.formatter import AnthropicChatFormatter, OpenAIChatFormatter
from agentscope.message import Msg
from agentscope.model import AnthropicChatModel, OpenAIChatModel


def make_minimax(model_name: str, base_url: str, **kwargs) -> AnthropicChatModel:
    return AnthropicChatModel(
        model_name=model_name,
        api_key=os.environ.get("MINIMAX_API_KEY", os.environ.get("DASHSCOPE_API_KEY", "")),
        client_kwargs={"base_url": os.environ.get("MINIMAX_BASE_URL", base_url)},
        stream=False,
        **kwargs,
    )


def make_openai(model_name: str, **kwargs) -> OpenAIChatModel:
    return OpenAIChatModel(
        model_name=model_name,
        api_key=os.environ.get("OPENAI_API_KEY", ""),
        stream=False,
        **kwargs,
    )


def msg_text(msg: Any) -> str:
    """Normalize AgentScope message content into plain text."""
    c = getattr(msg, "content", "")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        parts: list[str] = []
        for item in c:
            if isinstance(item, dict):
                if item.get("type") == "text" and item.get("text"):
                    parts.append(str(item.get("text")))
                elif "text" in item and item.get("text"):
                    parts.append(str(item.get("text")))
            else:
                parts.append(str(item))
        return "\n".join(parts).strip()
    return str(c)


def apply_generated_files(text: str, workdir: str) -> list[str]:
    """Parse '# /abs/or/rel/path' + fenced code blocks and write files."""
    pattern = re.compile(
        r"^#\s+(?P<path>[^\n]+)\n```(?:[a-zA-Z0-9_+-]+)?\n(?P<code>[\s\S]*?)\n```",
        re.MULTILINE,
    )
    written: list[str] = []

    for m in pattern.finditer(text):
        raw_path = m.group("path").strip()
        code = m.group("code")

        p = Path(raw_path)
        if not p.is_absolute():
            p = Path(workdir) / p
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(code, encoding="utf-8")
        written.append(str(p))

    return written


def _load_frontmatter(path: str) -> Dict[str, Any]:
    raw = Path(path).read_text(encoding="utf-8")
    fm = re.match(r"^---\s*\n([\s\S]*?)\n---\s*(?:\n|$)", raw)
    if not fm:
        return {}
    data = yaml.safe_load(fm.group(1))
    return data if isinstance(data, dict) else {}


def load_agent_config(config_path: str) -> Dict[str, Any]:
    """
    Load config from root AGENT.md and per-agent AGENT.md files.

    Supported root formats:
    1) YAML frontmatter (preferred)
    2) JSON fenced block (legacy)
    """
    root = _load_frontmatter(config_path)

    # Legacy JSON fallback
    if not root:
        raw = Path(config_path).read_text(encoding="utf-8")
        m = re.search(r"```json\s*(\{[\s\S]*\})\s*```", raw)
        if m:
            return json.loads(m.group(1))
        raise ValueError(
            f"No valid config found in {config_path}. Provide YAML frontmatter or JSON fenced block."
        )

    agents_dir = root.get("agents_dir", "")
    order = root.get("agent_order", [])

    if agents_dir and order:
        agents = []
        for slug in order:
            p = Path(agents_dir) / slug / "AGENT.md"
            data = _load_frontmatter(str(p))
            if not data:
                raise ValueError(f"Missing or invalid frontmatter in {p}")
            required = ["name", "provider", "model", "prompt"]
            miss = [k for k in required if k not in data]
            if miss:
                raise ValueError(f"{p} missing fields: {', '.join(miss)}")
            agents.append(
                {
                    "name": data["name"],
                    "provider": data["provider"],
                    "model": data["model"],
                    "prompt": data["prompt"],
                }
            )
        root["agents"] = agents

    return root


def make_agent(
    name: str,
    prompt: str,
    model: _as.model.ChatModelBase,
    formatter,
    max_iters: int,
) -> _agents.ReActAgent:
    return _agents.ReActAgent(
        name=name,
        sys_prompt=prompt,
        model=model,
        formatter=formatter,
        max_iters=max_iters,
    )


def build_agents(config: Dict[str, Any]) -> Dict[str, _agents.ReActAgent]:
    defaults = config.get("defaults", {})
    max_iters = int(defaults.get("max_iters", 8))
    minimax_base_url = defaults.get("minimax_base_url", "https://api.minimax.io/anthropic")

    built: Dict[str, _agents.ReActAgent] = {}

    for a in config.get("agents", []):
        name = a["name"]
        provider = a["provider"].lower()
        model_name = a["model"]
        prompt = a["prompt"]

        if provider == "minimax":
            model = make_minimax(model_name, minimax_base_url)
            formatter = AnthropicChatFormatter()
        elif provider == "openai":
            model = make_openai(model_name)
            formatter = OpenAIChatFormatter()
        else:
            raise ValueError(f"Unsupported provider '{provider}' for agent '{name}'")

        built[name] = make_agent(name, prompt, model, formatter, max_iters)

    required = ["Orchestrator", "Context-Engineer", "Coder", "Reviewer", "Skill-Agent"]
    missing = [r for r in required if r not in built]
    if missing:
        raise ValueError(f"Missing required agents in config: {', '.join(missing)}")

    return built


def validate_credentials(config: Dict[str, Any]) -> None:
    def _valid(v: str | None) -> bool:
        if not v:
            return False
        s = v.strip()
        if not s:
            return False
        bad_tokens = ["...", "your_", "your-", "yourkey", "changeme", "<", ">"]
        return not any(t in s.lower() for t in bad_tokens)

    providers = {str(a.get("provider", "")).lower() for a in config.get("agents", [])}

    if "minimax" in providers and not (
        _valid(os.environ.get("MINIMAX_API_KEY"))
        or _valid(os.environ.get("DASHSCOPE_API_KEY"))
    ):
        raise RuntimeError(
            "Missing/invalid MiniMax credentials: set real MINIMAX_API_KEY or DASHSCOPE_API_KEY (in .env or env)."
        )

    if "openai" in providers and not _valid(os.environ.get("OPENAI_API_KEY")):
        raise RuntimeError(
            "Missing/invalid OpenAI credentials: set real OPENAI_API_KEY (in .env or env)."
        )


def _save_skill(content: str, workdir: str) -> None:
    skill_dir = os.path.join(workdir, "skills")
    os.makedirs(skill_dir, exist_ok=True)
    m = re.search(r"^name:\s*(.+)$", content, re.MULTILINE)
    fname = m.group(1).strip().lower().replace(" ", "-") if m else "skill"
    path = os.path.join(skill_dir, f"{fname}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"\n✓ Skill saved → {path}")


async def run(task: str, workdir: str, config_path: str = "AGENT.md") -> Tuple[Any, Any, Any]:
    config = load_agent_config(config_path)
    validate_credentials(config)
    agents = build_agents(config)

    orchestrator = agents["Orchestrator"]
    context_engineer = agents["Context-Engineer"]
    coder = agents["Coder"]
    reviewer = agents["Reviewer"]
    skill_agent = agents["Skill-Agent"]

    print(f"\n{'='*60}\n  ORCHESTRATOR → analyzing task\n{'='*60}")
    try:
        plan = await orchestrator(Msg(role="user", content=task, name="User"))
    except Exception as e:
        raise RuntimeError(f"Orchestrator call failed: {e}") from e
    plan_text = msg_text(plan)
    print(plan_text)

    print(f"\n{'='*60}\n  CONTEXT-ENGINEER → summarizing\n{'='*60}")
    try:
        ctx = await context_engineer(Msg(
            role="user",
            content=f"Task: {task}\n\nPlan:\n{plan_text}",
            name="Orchestrator",
        ))
    except Exception as e:
        raise RuntimeError(f"Context-Engineer call failed: {e}") from e
    ctx_text = msg_text(ctx)
    print(ctx_text)

    print(f"\n{'='*60}\n  CODER → implementing\n{'='*60}")
    try:
        code = await coder(Msg(
            role="user",
            content=f"Plan:\n{plan_text}\n\nContext:\n{ctx_text}\n\nWorkdir: {workdir}",
            name="ContextEngineer",
        ))
    except Exception as e:
        raise RuntimeError(f"Coder call failed: {e}") from e
    code_text = msg_text(code)
    print(code_text)
    written_files = apply_generated_files(code_text, workdir)
    if written_files:
        print("\n✓ Files written:")
        for wf in written_files:
            print(f"- {wf}")

    print(f"\n{'='*60}\n  REVIEWER → reviewing\n{'='*60}")
    try:
        rev = await reviewer(Msg(
            role="user",
            content=f"Code to review:\n{code_text}",
            name="Coder",
        ))
    except Exception as e:
        raise RuntimeError(f"Reviewer call failed: {e}") from e
    rev_text = msg_text(rev)
    print(rev_text)

    skill_text = None
    if "APPROVED" in rev_text.upper():
        print(f"\n{'='*60}\n  SKILL-AGENT → creating reusable skill\n{'='*60}")
        try:
            sk = await skill_agent(Msg(
                role="user",
                content=(
                    f"Task: {task}\n\nApproved solution:\n{code_text}\n\n"
                    f"Save skill to: {workdir}/skills/"
                ),
                name="Reviewer",
            ))
        except Exception as e:
            raise RuntimeError(f"Skill-Agent call failed: {e}") from e
        sk_text = msg_text(sk)
        print(sk_text)
        skill_text = sk_text
        _save_skill(skill_text, workdir)
    else:
        print("\n⚠️ Reviewer flagged issues — rework recommended before skill creation.")

    return code, rev, skill_text


if __name__ == "__main__":
    import sys

    load_dotenv()

    default_config = "AGENT.md"
    cfg = load_agent_config(default_config)
    default_workdir = cfg.get("defaults", {}).get("workdir", "/home/raafael/AgentScope/eka")

    task = sys.argv[1] if len(sys.argv) > 1 else "Create a Flask API with GET /health returning {'status': 'ok'}"
    workdir = sys.argv[2] if len(sys.argv) > 2 else default_workdir
    config_path = sys.argv[3] if len(sys.argv) > 3 else default_config

    if task in {"--self-test", "--check"}:
        validate_credentials(cfg)
        built = build_agents(cfg)
        print(f"Self-test OK: loaded {len(built)} agents from config.")
        raise SystemExit(0)

    asyncio.run(run(task, workdir, config_path))
