# Coach Copilot

An assistant for powerlifting coaches. It answers questions about an athlete's training block and shows the sheet rows behind every answer. It runs with a local language model, so the training data can stay on your computer.

![The training block on the left, the questions on the right. The cell behind the answer is marked, and a proposed change waits for a confirmation.](docs/demo.jpg)

## Try it in five minutes

You need [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com/). No Google account and no API key.

```bash
git clone https://github.com/boldizsarnagy0518/Coach_copilot.git
cd Coach_copilot
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
uv run coach-demo
```

The two models are about 2.2 GB. The app opens at [http://localhost:8080](http://localhost:8080). Choose one of the two invented athletes and ask, for example:

- "What did I squat in week 3?"
- "Set the actual weight of my week 4 squat to 102.5"
- "Mit mond a videó a felhúzás beállásáról?"

Without Ollama you can still open the demo and look at the training block. The app then says that there is no model. It never shows a prepared answer.

## What it does

- **Reads the training sheet** in the coach's layout: weeks side by side, days below each other, Hungarian or English headers.
- **Marks the cells** that an answer is based on. Click a row under the answer to find it in the block.
- **Checks every answer with three lights**, like the referees at a meet. This is plain code, not a second model:
  - _Source:_ did the answer use your data at all?
  - _Rows:_ did the model read rows for the week and lift in the question?
  - _Numbers:_ is every number of the answer also in the source?
- **Changes a cell only after you confirm it.** You see the old and the new value first.
- **Keeps athletes apart.** The server gives the logged-in athlete to every tool. The model cannot see or choose the athlete.
- **Logs RPE and meet results** in a local DuckDB file, and calculates estimated maxes, IPF GL points and plates.
- **Searches your own video transcripts, notes and rulebooks**, and shows the passage and the time in the video.

![An answer about filming the squat, with the passage and the time in the video](docs/demo-video.jpg)

The athletes, numbers and videos in both pictures are invented.

## How it works

![Agent graph](agent_graph.png)

The model gets the question and a list of tools. It calls tools until it can answer, at most four per question. If the model answers a question without a tool, the app reads the sheet or searches the coach's files itself, and the model has to answer from that. Earlier versions also rewrote, classified, planned and graded with extra model calls. In [the measurement](evals/README.md) none of these steps was worth its time, so they are gone.

More details are in [Architecture.md](Architecture.md).

## How well it works

32 realistic questions, half English and half Hungarian, asked to `qwen2.5:3b` on a laptop without a GPU, with the demo data:

| | Right tool | Right tool and right answer |
| --- | --- | --- |
| First run, questions the app had never seen | 29 of 32 | **24 of 32** |
| After fixing three faults that this run showed | 31 of 32 | 26 of 32 |

The second number is a little optimistic, because the questions were no longer new. In this run English had 14 of 16 right and Hungarian 12 of 16. All three Hungarian technique questions failed. "Right" means that the expected facts are in the answer. The wording can still be bad.

All answers are published unedited, with the failures: [first run](evals/RESULTS-first-run.md), [second run](evals/RESULTS.md). [How it was measured](evals/README.md).

## Use it with your own data

```bash
cp .env.example .env
uv run coach
```

1. Create a Google service account, save its key as `secrets/credentials.json`, and share each athlete's spreadsheet with it. Give edit rights only if the app may write to the sheet.
2. Add every athlete to `ATHLETE_PINS` in `.env`. The key is the exact title of the spreadsheet: `ATHLETE_PINS={"Example Athlete": "choose-your-own-pin"}`
3. Name the tabs `C1B1`, `C1B2` and so on (cycle and block). The app opens the newest one.

To use Gemini instead of Ollama, set `LLM_PROVIDER=gemini`, `EMBEDDING_PROVIDER=gemini` and `GEMINI_API_KEY`. Your questions and the sheet rows are then sent to Google.

### Your own files

| Folder              | Files                  | Shown in the answer |
| ------------------- | ---------------------- | ------------------- |
| `data/transcripts/` | `.srt`, `.vtt`, `.txt` | title and time      |
| `data/notes/`       | `.md`                  | title               |
| `data/rules/`       | `.pdf`                 | title and page      |

Restart the app after a change. Git ignores the files in these folders. The rulebooks belong to their publishers, so download them from the official pages: [IPF](https://www.powerlifting.sport/rules/codes/info/technical-rules), [USA Powerlifting](https://www.usapowerlifting.com/rulebook/), [Special Olympics (PDF)](https://media.specialolympics.org/resources/sports-essentials/sport-rules/Sports-Essentials-Powerlifting-Rules-2024.pdf).

## Safety

- The app listens on `127.0.0.1`, so only your computer can open it. `HOST` changes this.
- Five wrong PINs lock an athlete for 15 minutes.
- The secret for the login cookie is random and created on the first start.
- Web search sends the search text to a search engine. LangFuse tracing is off, and sends full chats to LangFuse if you turn it on.

## Development

```bash
uv run pytest
```

The tests need no model, no Google account and no network. A GitHub Actions workflow runs them on every pull request.

```
src/
├── app.py             # Interface (NiceGUI)
├── sheet_view.py      # Draws the training block
├── evidence.py        # The three lights
├── training_sheet.py  # Reads the coach's sheet layout
├── demo.py            # Two invented athletes
├── athlete.py, auth.py  # Who is logged in
├── rag.py, transcripts.py  # Search in your own files
├── agent/             # LangGraph graph and runner
└── tools/             # What the model can call
evals/                 # Questions and measurement
```

## Known limits

- **The small model makes mistakes.** It can choose the wrong tool, use the wrong passage or mix up numbers. Its Hungarian is often clumsy and sometimes makes no sense.
- **White lights do not mean that the answer is right.** They show that data was read and that the numbers exist in it. Only 1 of the 14 failed answers in the two runs had a red light. Read the marked cells before you act on an answer.
- **Search was measured with seven short passages.** I do not know yet how good it is with a large library. For a Hungarian question the embedding model prefers Hungarian files, even when an English file has the answer. A multilingual embedding model would probably help. I have not tried one.
- **An answer takes about 15 seconds** (median of the first run, Intel i5-1335U laptop, no GPU, 16 GB memory), and up to 40 seconds with long passages. It takes longer when the computer is busy.
- **RPE sets and meet results are saved at once,** without a confirm step. The app cannot delete them yet.
- **Anyone with a PIN sees one athlete.** There is no separate coach account for all athletes.
- **Not tested in this version:** real Google Sheets, Gemini, the YouTube channel tools, LangFuse and the Docker files. The tests and the demo use invented data only.
- The app reads the coach's layout: a row with "Week 1", "Week 2" and so on, and under it a header row for each day. Other layouts can be shown, but the model may read them wrongly.

---

_Built by [Boldizsár Nagy](https://www.linkedin.com/in/nagy-boldizsar0518/)_
