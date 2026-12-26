"""Google Sheets tools with LangChain decorators."""

import re
from typing import Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

import gspread
from google.oauth2.service_account import Credentials
from src.athlete import NO_ATHLETE, current_athlete
from src.config import settings
from src.training_sheet import DAYS, cell_ref, parse, plain, select, week_in


SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.readonly",
]

MAX_LINES = 60
NO_SHEET = "Error: no training sheet is available for the logged-in athlete."


class ReadSheetInput(BaseModel):
    exercise: str = Field(
        default="", description="One exercise, e.g. 'squat'. Empty for all exercises."
    )
    week: str = Field(default="", description="Week number, or 'latest'. Empty for all weeks.")
    block: str = Field(default="", description="Leave empty for the current block.")


class UpdateCellInput(BaseModel):
    exercise: str = Field(description="Exercise, e.g. 'squat'")
    value: str = Field(description="The new value")
    week: str = Field(default="", description="Week number, e.g. '4'")
    field: Literal["actual_weight", "planned_weight", "sets", "reps", "rpe", "note"] = Field(
        default="actual_weight",
        description="actual_weight is what was lifted, planned_weight is what the coach planned",
    )
    day: str = Field(default="", description="Only if the exercise is on two days of the week")
    block: str = Field(default="", description="Leave empty for the current block.")


def _get_client():
    """Google Sheets client, or None without credentials. The demo replaces this."""
    path = settings.google_sheets_credentials_path
    if not path.exists():
        return None
    creds = Credentials.from_service_account_file(str(path), scopes=SCOPES)
    return gspread.authorize(creds)


def open_athlete_sheet(athlete: str):
    """Open the spreadsheet whose title is exactly the athlete's name.

    There is no fallback: with no match, or with two equal titles, nothing opens.
    """
    client = _get_client()
    if not client or not athlete:
        return None
    matches = client.openall(athlete)
    return matches[0] if len(matches) == 1 else None


def why_no_sheet(athlete: str) -> str:
    """What the user has to do when no spreadsheet opens."""
    path = settings.google_sheets_credentials_path
    if not path.exists():
        return f"No training sheet: the Google key is missing. Save it as {path.as_posix()} and reload this page."
    return (
        f"No training sheet found. Exactly one spreadsheet with the title '{athlete}' "
        "has to be shared with the Google service account."
    )


def get_newest_sheet(spreadsheet) -> str:
    """Get the newest worksheet by CnBn naming convention (highest C and B numbers)."""
    if not spreadsheet:
        return None

    worksheets = spreadsheet.worksheets()

    # Find sheets matching CnBn pattern and sort by (cycle, block) numbers
    cnbn_sheets = []
    for ws in worksheets:
        match = re.match(r"C(\d+)B(\d+)", ws.title, re.IGNORECASE)
        if match:
            cycle, block = int(match.group(1)), int(match.group(2))
            cnbn_sheets.append((cycle, block, ws.title))

    if cnbn_sheets:
        # Sort by cycle desc, then block desc - get the newest
        cnbn_sheets.sort(reverse=True)
        newest = cnbn_sheets[0][2]
        return newest

    # Fallback to first sheet if no CnBn pattern found
    return spreadsheet.sheet1.title


def load_grid(spreadsheet, block: str = "") -> tuple[str, list[list[str]]]:
    """Name and cells of a tab. An unknown or empty name means the newest block."""
    titles = [ws.title for ws in spreadsheet.worksheets()]
    title = block if block in titles else get_newest_sheet(spreadsheet)
    return title, spreadsheet.worksheet(title).get_all_values()


@tool(args_schema=ReadSheetInput, response_format="content_and_artifact")
def read_training_sheet(
    exercise: str = "", week: str = "", block: str = "", config: RunnableConfig = None
) -> tuple[str, dict | None]:
    """The athlete's training block: planned and lifted weights, sets, reps, RPE and notes for every week and day. Edzésterv, súlyok, hetek."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE, None
    spreadsheet = open_athlete_sheet(athlete)
    if not spreadsheet:
        return NO_SHEET, None

    title, grid = load_grid(spreadsheet, block)
    entries, note = parse(grid), ""
    if entries:
        found = select(entries, exercise, week)
        if not found and select(entries, "", week):
            # The name can be in another language, so the model gets all rows of the week.
            found = select(entries, "", week)
            note = f"No exercise is called '{exercise}'. These are all exercises:\n"
        if not found:
            weeks = ", ".join(dict.fromkeys(e.week for e in entries if e.week))
            return f"No matching rows in {title}. Weeks in this sheet: {weeks}", None
        lines = [{"ref": e.ref, "text": e.text()} for e in found]
    else:
        # A sheet with another layout: show the rows as they are.
        lines = [
            {
                "ref": cell_ref(r, 1),
                "text": " | ".join(c.strip() for c in row if c.strip()),
            }
            for r, row in enumerate(grid, 1)
            if any(c.strip() for c in row)
        ]
    if not lines:
        return "No training data found.", None

    shown = lines[:MAX_LINES]
    head = f"{note}Training sheet {title}, {len(shown)} of {len(lines)} rows:"
    body = "\n".join(f"[{line['ref']}] {line['text']}" for line in shown)
    source = {"kind": "sheet", "sheet": title, "lines": shown}
    return f"{head}\n{body}", {"sources": [source]}


@tool(args_schema=UpdateCellInput, response_format="content_and_artifact")
def update_training_cell(
    exercise: str,
    value: str,
    week: str = "",
    field: str = "actual_weight",
    day: str = "",
    block: str = "",
    config: RunnableConfig = None,
) -> tuple[str, dict | None]:
    """Propose a change in the training block, e.g. the weight that was lifted. The user has to confirm it before it is written."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE, None
    spreadsheet = open_athlete_sheet(athlete)
    if not spreadsheet:
        return NO_SHEET, None

    value = str(value).strip()
    if field != "note":
        value = re.sub(r"\s*kg$", "", value, flags=re.I)
    if value[:1] in tuple("=+-@"):
        return "Error: formulas are not accepted. Nothing was written.", None

    # Small models sometimes forget the week. Then the question decides.
    week = week or week_in(block) or week_in(config["configurable"].get("question", ""))
    title, grid = load_grid(spreadsheet, block)
    found = select(parse(grid), exercise, week)
    if day and len(found) > 1:
        wanted = DAYS.get(plain(day), day)
        found = [e for e in found if e.day == wanted] or found
    if len(found) != 1:
        options = "; ".join(e.text() for e in found) or "no matching row"
        return f"Error: this does not name exactly one row in {title}: {options}. Nothing was written.", None
    entry = found[0]
    column = {"actual_weight": "actual", "planned_weight": "weight"}.get(field, field)
    if column not in entry.columns:
        return f"Error: {title} has no column for '{field}'. Nothing was written.", None

    label = ", ".join(
        p for p in (f"Week {entry.week}", entry.day, entry.exercise, field.replace("_", " ")) if p
    )
    cell, old = entry.cell(column), entry.values.get(column, "")
    return (
        f"Proposed change in {title} {cell} ({label}): {old or 'empty'} -> {value}. "
        "It is NOT written yet. Tell the user to press 'Write to the sheet'.",
        {
            "update": {"kind": "sheet", "sheet": title, "cell": cell, "label": label, "old": old, "new": value},
            "sources": [
                {"kind": "sheet", "sheet": title, "lines": [{"ref": entry.ref, "text": entry.text()}]}
            ],
        },
    )


def apply_cell_update(athlete: str, update: dict) -> str:
    """Write a proposed change. Only the confirm button of the interface calls this."""
    spreadsheet = open_athlete_sheet(athlete)
    if not spreadsheet:
        return NO_SHEET
    worksheet = spreadsheet.worksheet(update["sheet"])
    now = worksheet.acell(update["cell"]).value or ""
    if now != update["old"]:
        return (
            f"Not saved: {update['cell']} is now '{now}', not '{update['old']}'. "
            "Please ask for the change again."
        )
    worksheet.update_acell(update["cell"], update["new"])
    return f"Saved: {update['sheet']} {update['cell']} is now '{update['new']}'."


@tool
def list_training_sheets(config: RunnableConfig = None) -> str:
    """Names of all training blocks of the athlete. The last one is the current block."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE
    spreadsheet = open_athlete_sheet(athlete)
    if not spreadsheet:
        return NO_SHEET

    sheets = [ws.title for ws in spreadsheet.worksheets()]
    return f"Worksheets ({len(sheets)}): " + ", ".join(sheets)


ALL_TOOLS = [read_training_sheet, update_training_cell, list_training_sheets]
