# Architecture

## One question, step by step

1. The page knows the logged-in athlete from the session on the server.
2. `agent/runner.py` starts the graph and puts the athlete into the run configuration.
3. The **agent** step sends the question and the tool list to the model. The model asks for a tool or writes the answer.
4. The **tools** step runs the tool. The tool reads the athlete from the run configuration (`athlete.py`). The athlete is not a tool argument, so the model can neither see nor change it. Without an athlete the tool refuses.
5. If the model answers a question without any tool, the app replaces this answer: it calls `read_training_sheet` if the question names a week, and `search_knowledge` if not. Then the model answers from the result.
6. If the user wants to save something in a longer chat and the model calls no tool, the app asks once more without the earlier messages. A small model can copy its last answer instead of making a proposal.
7. The RPE chart exists for the model only after the user wrote "RPE" in the chat. Without it, the prompt and the tools are the same as before the chart, and a test compares them. A result from the chart is the answer itself, because the small model left out the method, or guessed a weight when the chart had no value.
8. Steps 3 and 4 repeat, at most four tool calls per question. After that the model has to answer.
9. The page shows the answer, the rows or passages that the tools returned, and one neutral line from `evidence.py`. The line says what the code compared. It never says that the answer is right.

The conversation, including tool requests and tool results, stays in the graph state during a question. Between questions the app keeps only the text of the last ten messages.

## Writing

No tool writes. `update_training_cell`, `log_rpe` and `record_meet_result` only return a proposal, and the page shows it on the same confirm card. Only the button on this card calls a writer (`WRITERS` in `app.py`):

| Proposal     | Writer                                |
| ------------ | ------------------------------------- |
| sheet change | `apply_cell_update` (`sheets.py`)     |
| RPE entry    | `save_set` (`rpe_logger.py`)          |
| meet result  | `save_meet_result` (`meet_tracker.py`) |

For a sheet change the app finds the cell from exercise, week and field, and shows the old and the new value. Before it writes, it reads the cell again and refuses if the value changed in the meantime. Formulas are refused.

## Data

| Data                          | Where                                            | Separated by           |
| ----------------------------- | ------------------------------------------------ | ---------------------- |
| Training blocks               | Google Sheets, or memory in the demo             | spreadsheet title      |
| RPE log, meet results         | DuckDB, `data/athlete_data.duckdb`               | `athlete` column       |
| Videos, notes, rulebooks      | your files, indexed in `data/chroma_db/`         | shared by all athletes |
| Uploads in a chat             | memory                                           | chat                   |
| Saved chats, last 10          | `.nicegui/` on the server                        | browser and athlete    |

Rows from an older database without an athlete stay in the file, but no tool shows them.

## Tools

| Tool                                                                       | File                |
| -------------------------------------------------------------------------- | ------------------- |
| `read_training_sheet`, `update_training_cell`, `list_training_sheets`      | `sheets.py`         |
| `search_knowledge`                                                         | `knowledge.py`      |
| `log_rpe`, `get_rpe_history`                                               | `rpe_logger.py`     |
| `record_meet_result`, `get_meet_results`                                   | `meet_tracker.py`   |
| `calculate_e1rm`, `calculate_training_weight`, `calculate_ipf_gl`, `calculate_plates` | `calculators.py`, `rpe_chart.csv` |
| `search_web`, `competition_countdown`                                      | `web_search.py`     |
| `load_youtube_transcript`, and five channel tools that need an API key     | `youtube.py`        |
