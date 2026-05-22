---
defaults:
  workdir: /home/raafael/AgentScope/eka
  max_iters: 8
  minimax_base_url: https://api.minimax.io/anthropic
agents_dir: /home/raafael/AgentScope/eka/agents
agent_order:
  - orchestrator
  - context-engineer
  - coder
  - reviewer
  - skill-agent
---

# Team Configuration

This root AGENT.md defines runtime defaults and where to load per-agent AGENT.md files.
Each agent has its own file under `agents/<slug>/AGENT.md`.
