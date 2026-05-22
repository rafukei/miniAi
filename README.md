# AgentScope Coding Team (Config-driven)

You now configure agents in **`AGENT.md`** (not hardcoded in Python).

## What changed

- Agent names, models, prompts moved to `AGENT.md`
- `team.py` reads config at runtime
- Cleaner structure for editing models/prompts
- Better setup docs with Python virtual environment

---

## Project structure

```text
/home/raafael/AgentScope/eka/
├── AGENT.md                     # Root defaults + agent loading order
├── agents/
│   ├── orchestrator/AGENT.md
│   ├── context-engineer/AGENT.md
│   ├── coder/AGENT.md
│   ├── reviewer/AGENT.md
│   └── skill-agent/AGENT.md
├── team.py                      # Pipeline runtime
├── requirements.txt
├── .env.example
├── README.md
└── skills/                      # Generated SKILL.md files
```

---

## 1) Create Python virtual environment

```bash
cd /home/raafael/AgentScope/eka
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

To leave venv:

```bash
deactivate
```

---

## 2) Environment variables (.env supported)

`team.py` now auto-loads `.env` via `python-dotenv`.

```bash
cp .env.example .env
# edit .env and set keys
```

You can still export in shell if preferred:

```bash
export MINIMAX_API_KEY="your_minimax_key"
# or export DASHSCOPE_API_KEY="your_dashscope_key"
# export OPENAI_API_KEY="your_openai_key"  # only if any agent uses provider: openai
export MINIMAX_BASE_URL="https://api.minimax.io/anthropic"  # optional
```

---

## 3) Configure agents in AGENT.md

Architecture now uses **one AGENT.md per agent**.

- Root file: `/home/raafael/AgentScope/eka/AGENT.md`
  - `defaults`
  - `agents_dir`
  - `agent_order`

- Per-agent files:
  - `agents/orchestrator/AGENT.md`
  - `agents/context-engineer/AGENT.md`
  - `agents/coder/AGENT.md`
  - `agents/reviewer/AGENT.md`
  - `agents/skill-agent/AGENT.md`

Edit each agent's own file for `provider`, `model`, and `prompt`.
No Python code edits needed.

---

## 4) Run

```bash
# default task
python3 team.py

# custom task
python3 team.py "Create a FastAPI endpoint /hello"

# custom workdir
python3 team.py "Your task" /path/to/workdir

# custom config file
python3 team.py "Your task" /path/to/workdir /path/to/AGENT.md
```

---

## Pipeline flow

1. Orchestrator: plan
2. Context-Engineer: summarize constraints/context
3. Coder: implementation output
4. Reviewer: approve or request changes
5. Skill-Agent: write reusable SKILL.md when approved

---

## Troubleshooting

- `No JSON code block found in AGENT.md`
  - Ensure AGENT.md includes one fenced block starting with ```json and ending with ```
- `Missing required agents in config`
  - Ensure all 5 names exist: Orchestrator, Context-Engineer, Coder, Reviewer, Skill-Agent
- Auth errors
  - Verify `MINIMAX_API_KEY`/`DASHSCOPE_API_KEY` and `OPENAI_API_KEY`
