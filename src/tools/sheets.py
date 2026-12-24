"""Google Sheets tools with LangChain decorators."""

import re
from pathlib import Path
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

import gspread
from google.oauth2.service_account import Credentials
from src.athlete import NO_ATHLETE, current_athlete
from src.config import settings
from src.training_sheet import cell_ref, parse, select


SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.readonly",
]

MAX_LINES = 60
NO_SHEET = "Error: no training sheet is available for the logged-in athlete."


class ReadSheetInput(BaseModel):
    """Input for reading the training sheet."""

    exercise: str = Field(
        default="", description="Only this exercise, e.g. 'squat'. Empty for all exercises."
    )
    week: str = Field(
        default="", description="Only this week: a number, or 'latest'. Empty for all weeks."
    )
    sheet_name: str = Field(default="", description="Leave empty for the newest block.")


class UpdateCellInput(BaseModel):
    """Input for proposing a change in the training sheet."""

    cell: str = Field(description="The reference in square brackets, e.g. K12")
    value: str = Field(description="The new value")
    field: str = Field(
        default="",
        description="What to change in that line: sets, reps, weight, rpe, actual or note",
    )
    sheet_name: str = Field(default="", description="Leave empty for the newest block.")


def _get_client(credentials_path: str = None):
    """Shared helper to get authenticated gspread client."""
    creds_path = (
        Path(credentials_path)
        if credentials_path
        else settings.google_sheets_credentials_path
    )
    if not creds_path.exists():
        return None

    creds = Credentials.from_service_account_file(str(creds_path), scopes=SCOPES)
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


def list_all_spreadsheets(credentials_path: str = None) -> list[dict]:
    """List all available spreadsheets (for UI/Login)."""
    client = _get_client(credentials_path)
    if not client:
        return []

    try:
        return [{"name": s.title, "id": s.id} for s in client.openall()]
    except Exception:
        return []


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


def load_grid(spreadsheet, sheet_name: str = "") -> tuple[str, list[list[str]]]:
    """Name and cells of a tab. An unknown or empty name means the newest block."""
    titles = [ws.title for ws in spreadsheet.worksheets()]
    title = sheet_name if sheet_name in titles else get_newest_sheet(spreadsheet)
    return title, spreadsheet.worksheet(title).get_all_values()


@tool(args_schema=ReadSheetInput, response_format="content_and_artifact")
def read_training_sheet(
    exercise: str = "", week: str = "", sheet_name: str = "", config: RunnableConfig = None
) -> tuple[str, dict | None]:
    """Read the logged-in athlete's training plan and results: exercises, sets, reps, weights, RPE."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE, None
    spreadsheet = open_athlete_sheet(athlete)
    if not spreadsheet:
        return NO_SHEET, None

    title, grid = load_grid(spreadsheet, sheet_name)
    entries = parse(grid)
    if entries:
        found = select(entries, exercise, week)
        if not found:
            names = ", ".join(dict.fromkeys(e.exercise for e in entries))
            return f"No matching rows in {title}. Exercises in this sheet: {names}", None
        lines = [{"ref": e.ref, "last_ref": e.last_ref, "text": e.text()} for e in found]
    else:
        # A sheet with another layout: show the rows as they are.
        lines = [
            {
                "ref": cell_ref(r, 1),
                "last_ref": cell_ref(r, len(row)),
                "text": " | ".join(c.strip() for c in row if c.strip()),
            }
            for r, row in enumerate(grid, 1)
            if any(c.strip() for c in row)
        ]
    if not lines:
        return "No training data found.", None

    shown = lines[:MAX_LINES]
    head = f"Training sheet {title}, {len(shown)} of {len(lines)} rows:"
    body = "\n".join(f"[{line['ref']}] {line['text']}" for line in shown)
    source = {"kind": "sheet", "sheet": title, "lines": shown}
    return f"{head}\n{body}", {"sources": [source]}


@tool(args_schema=UpdateCellInput, response_format="content_and_artifact")
def update_training_cell(
    cell: str,
    value: str,
    field: str = "",
    sheet_name: str = "",
    config: RunnableConfig = None,
) -> tuple[str, dict | None]:
    """Propose a change to one cell of the training sheet. The user has to confirm it before it is written."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE, None
    spreadsheet = open_athlete_sheet(athlete)
    if not spreadsheet:
        return NO_SHEET, None

    cell, value, field = cell.strip(" []").upper(), str(value).strip(), field.strip().lower()
    if not re.fullmatch(r"[A-Z]{1,3}[1-9]\d*", cell):
        return f"Error: '{cell}' is not a single cell like K12. Nothing was written.", None
    if value[:1] in tuple("=+-@") and not re.fullmatch(r"[+-]?\d+([.,]\d+)?", value):
        return "Error: formulas are not accepted. Nothing was written.", None

    title, grid = load_grid(spreadsheet, sheet_name)
    entries = parse(grid)
    label = ""
    if field:
        entry = next((e for e in entries if e.ref == cell), None)
        if not entry or field not in entry.columns:
            return f"Error: no '{field}' found for {cell}. Nothing was written.", None
        cell = entry.cell(field)
    for e in entries:
        for name in e.columns:
            if e.cell(name) == cell:
                week = f"Week {e.week}" if e.week else ""
                label = ", ".join(p for p in (week, e.day, e.exercise, name) if p)

    old = spreadsheet.worksheet(title).acell(cell).value or ""
    update = {"sheet": title, "cell": cell, "label": label, "old": old, "new": value}
    return (
        f"Proposed change in {title}, {cell}{f' ({label})' if label else ''}: "
        f"'{old}' -> '{value}'. It is NOT written yet. The user has to confirm it with the button.",
        {"update": update},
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
    """List the training blocks (tabs) in the logged-in athlete's spreadsheet."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE
    spreadsheet = open_athlete_sheet(athlete)
    if not spreadsheet:
        return NO_SHEET

    sheets = [ws.title for ws in spreadsheet.worksheets()]
    return f"Worksheets ({len(sheets)}): " + ", ".join(sheets)


ALL_TOOLS = [read_training_sheet, update_training_cell, list_training_sheets]
