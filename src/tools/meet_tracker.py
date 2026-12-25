"""Meet results tracker with DuckDB persistence."""

from datetime import date

import duckdb
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from src.athlete import NO_ATHLETE, current_athlete
from src.config import settings


def _get_db_connection():
    """Get DuckDB connection and ensure tables exist."""
    conn = duckdb.connect(str(settings.duckdb_path))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS meet_results (
            meet_date DATE NOT NULL,
            meet_name VARCHAR NOT NULL,
            weight_class VARCHAR,
            squat DOUBLE,
            bench DOUBLE,
            deadlift DOUBLE,
            total DOUBLE,
            place INTEGER,
            notes VARCHAR DEFAULT '',
            athlete VARCHAR
        )
        """
    )
    # Rows from older versions have no athlete. They stay stored but are not shown.
    conn.execute("ALTER TABLE meet_results ADD COLUMN IF NOT EXISTS athlete VARCHAR")
    return conn


class MeetResultInput(BaseModel):
    """Input schema for recording meet results."""

    meet_name: str = Field(description="Competition name")
    meet_date: str = Field(description="Competition date (YYYY-MM-DD)")
    squat: float = Field(description="Best squat in kg")
    bench: float = Field(description="Best bench press in kg")
    deadlift: float = Field(description="Best deadlift in kg")
    weight_class: str = Field(default="", description="Weight class (e.g., '83kg', '93kg')")
    placing: int = Field(default=0, description="Placing in competition (0 if unknown)")
    notes: str = Field(default="", description="Optional notes")


def meet_text(entry: dict) -> tuple[str, str]:
    """(which meet, the lifts and the total)"""
    place = f"place {entry['place']}" if entry["place"] > 0 else ""
    meet = ", ".join(p for p in (entry["name"], entry["date"], entry["weight_class"], place) if p)
    total = entry["squat"] + entry["bench"] + entry["deadlift"]
    lifts = f"squat {entry['squat']:g}, bench press {entry['bench']:g}, deadlift {entry['deadlift']:g}"
    return meet, f"{lifts}, total {total:g} kg"


@tool(args_schema=MeetResultInput, response_format="content_and_artifact")
def record_meet_result(
    meet_name: str,
    meet_date: str,
    squat: float,
    bench: float,
    deadlift: float,
    weight_class: str = "",
    placing: int = 0,
    notes: str = "",
    config: RunnableConfig = None,
) -> tuple[str, dict | None]:
    """Record a competition/meet result. The user has to confirm it before it is saved."""
    if not current_athlete(config):
        return NO_ATHLETE, None
    try:
        day = date.fromisoformat(meet_date.strip())
    except ValueError:
        return "Error: the date has to look like 2026-05-31. Nothing was saved.", None
    entry = {
        "name": meet_name,
        "date": day.isoformat(),
        "weight_class": weight_class,
        "squat": squat,
        "bench": bench,
        "deadlift": deadlift,
        "place": placing,
        "notes": notes,
    }
    return (
        f"Proposed meet result: {': '.join(meet_text(entry))}. "
        "It is NOT saved yet. Tell the user to press 'Write to the log'.",
        {"update": {"kind": "meet", **entry}},
    )


def save_meet_result(athlete: str, entry: dict) -> str:
    """Save a proposed result. Only the confirm button of the interface calls this."""
    if not athlete:
        return NO_ATHLETE
    total = entry["squat"] + entry["bench"] + entry["deadlift"]
    conn = _get_db_connection()
    try:
        best = conn.execute(
            "SELECT MAX(total) FROM meet_results WHERE athlete = ?", [athlete]
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO meet_results
            (athlete, meet_date, meet_name, weight_class, squat, bench, deadlift, total, place, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [athlete, entry["date"], entry["name"], entry["weight_class"], entry["squat"], entry["bench"],
             entry["deadlift"], total, entry["place"], entry["notes"]],
        )
    finally:
        conn.close()
    text = f"Saved: {': '.join(meet_text(entry))}."
    if best and total > best:
        text += f" A new best total: +{total - best:g} kg."
    elif best and total < best:
        text += f" This is {best - total:g} kg below the best total."
    return text


@tool
def get_meet_results(config: RunnableConfig = None) -> str:
    """All competitions (versenyek) of the athlete: lifts, total, place, records (PR) and how the total changed."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE

    conn = _get_db_connection()
    try:
        meets = conn.execute(
            """
            SELECT meet_date, meet_name, weight_class, place, squat, bench, deadlift, total
            FROM meet_results
            WHERE athlete = ?
            ORDER BY meet_date DESC
            """,
            [athlete],
        ).fetchall()
    finally:
        conn.close()
    if not meets:
        return "No competition results recorded yet."

    names = ("squat", "bench press", "deadlift", "total")
    lines = ["Competitions, latest first:"]
    for number, (day, name, weight_class, place, *lifts) in enumerate(meets[:20]):
        details = [f"{n} {kg:g} kg" for n, kg in zip(names, lifts) if kg]
        details += [f"place {place}"] if place else []
        details += [f"weight class {weight_class}"] if weight_class else []
        latest = " (latest)" if number == 0 else ""
        lines.append(f"- {day} {name}{latest}: {', '.join(details)}")
    best = [max(m[4 + i] or 0 for m in meets) for i in range(4)]
    # Both languages, because the small model mixes up the lifts in Hungarian answers.
    both = ("squat (guggolás)", "bench press (fekvenyomás)", "deadlift (felhúzás)", "total (összetett)")
    lines.append("Personal records: " + ", ".join(f"{n} {kg:g} kg" for n, kg in zip(both, best)))
    if len(meets) > 1:
        change = meets[0][7] - meets[1][7]
        lines.append(f"Change of the total from the previous meet to the latest: {change:+g} kg")
    return "\n".join(lines)


ALL_TOOLS = [record_meet_result, get_meet_results]
