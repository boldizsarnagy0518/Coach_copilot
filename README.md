# Coach Copilot

**AI-powered Powerlifting Coach Assistant** built with **LangGraph**, **RAG**, and **NiceGUI**.

An **agentic system** that acts as a personalized powerlifting coach. It classifies user input, retrieves knowledge from documents and YouTube, and uses specialized tools for calculations.

![Agent Graph](agent_graph.png)

## Key Features

- **Smart Input Classification**: LLM-powered routing (commands skip RAG, questions use full pipeline)
- **Multi-Athlete Support**: PIN-protected login, per-athlete Google Sheets access
- **Agentic Workflow (LangGraph)**:
  - Planning node for complex query analysis
  - Hybrid RAG with document grading
  - Web search fallback for current information
- **Powerlifting Tools**: E1RM calculator, IPF GL Points, Plate Loading
- **Dual LLM Support**: Ollama (local) or Gemini (API)
- **YouTube Integration**: Transcript extraction from coaching videos

## Quick Start

```bash
# Clone
git clone https://github.com/boldizsarnagy0518/Coach_copilot.git
cd Coach_copilot

# Install (using uv - fast Python package manager)
uv sync

# Configure
cp .env.example .env
# Edit .env with your settings

# Run
uv run coach
```

Open [http://localhost:8080](http://localhost:8080). Stop the app with `Ctrl+C`.

To log in and chat you also need:

- a Google service account file at `secrets/credentials.json`, with the athletes' spreadsheets shared with that account
- an Ollama server with the models named in `.env`, or a Gemini API key with `LLM_PROVIDER=gemini` and `EMBEDDING_PROVIDER=gemini`

## Configuration

Key settings in `.env`:

```env
# LLM Provider: "ollama" or "gemini"
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_FAST_MODEL=qwen2.5:0.5b

# For Gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-2.0-flash
GEMINI_FAST_MODEL=gemini-2.0-flash-lite

# Athlete PINs. Key: the exact title of the athlete's Google spreadsheet.
ATHLETE_PINS={"Example Athlete": "choose-your-own-pin"}
```

## Rulebooks

The rulebooks belong to their publishers, so this repository does not include them. Download the current version from the official page:

- [IPF Technical Rules](https://www.powerlifting.sport/rules/codes/info/technical-rules)
- [USA Powerlifting Rulebook](https://www.usapowerlifting.com/rulebook/)
- [Special Olympics Powerlifting Rules, 2024 (PDF)](https://media.specialolympics.org/resources/sports-essentials/sport-rules/Sports-Essentials-Powerlifting-Rules-2024.pdf)

Put your PDF files in `data/rules/`. Git ignores PDF files in that folder. The app indexes them, together with the `.md` files in `data/notes/`, on the first start. If you add a file later, stop the app, delete the `data/chroma_db/` folder and start the app again.

## Sample Data

The RPE log and the competition results are stored in `data/athlete_data.duckdb`. This file is not in the repository. To create it with fictional data:

```bash
uv run python -m src.utils.seed_data
```

The script does not change a database that already has rows.

## Project Structure

```
src/
├── agent/           # LangGraph workflow
│   ├── graph.py     # State machine with tool calling
│   ├── nodes.py     # Classify, Plan, Retrieve, Grade, Generate
│   └── state.py     # Pydantic state schema
├── tools/           # LangChain tools
│   ├── calculators.py
│   ├── sheets.py
│   ├── youtube.py
│   └── web_search.py
├── app.py           # NiceGUI frontend
├── config.py        # Settings
├── llm.py           # Provider abstraction
├── rag.py           # Vector store (ChromaDB)
└── utils/
    └── seed_data.py # Fictional sample data
data/
├── notes/           # Links to recommended articles, and your own notes
└── rules/           # Your own rulebook PDFs (not in Git)
```

## Tech Stack

| Component       | Technology      |
| --------------- | --------------- |
| Orchestration   | LangGraph       |
| LLM             | Ollama / Gemini |
| Embeddings      | Ollama / Gemini |
| Vector Store    | ChromaDB        |
| UI              | NiceGUI         |
| Package Manager | uv              |

## Development

```bash
# Run tests (see Known limits)
uv run pytest
```

## Known limits

Checked on 24 December 2026 on Windows 11, in a clean clone with the settings from `.env.example`, without Google credentials and without an Ollama server.

- **Login:** without Google credentials the login page opens, but it shows "No athletes found" and you cannot continue.
- **Knowledge base:** the repository contains no rulebooks or coaching texts, only [links to articles](data/notes/README.md). Add your own files to get useful document search. Without Ollama the app starts, but it logs a warning and indexes nothing.
- **Tests:** `uv run pytest` stops with import errors in 4 of the 8 test files, because they expect an older module layout. In the other 4 files, 15 tests pass and 11 fail.
- **RPE history:** the `get_rpe_history` tool returns a DuckDB syntax error.
- **Re-indexing:** `FORCE_REINDEX=true` adds every document a second time (checked with stand-in embeddings). Delete `data/chroma_db/` instead.
- **Security:** the app listens on all network interfaces, not only on `localhost`. The code has no limit on PIN attempts. Do not put it on the public internet.
- **`restart.ps1`:** it is written to stop every Python process on the computer, not only this app. It was not run.
- **Not tested:** chat answers with a live model, Gemini, Google Sheets, YouTube, web search and Docker.

---

_Built by [Boldizsár Nagy](https://www.linkedin.com/in/boldizsarnagy/)_
