"""RPE Logger tool with DuckDB persistence."""

import duckdb
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from src.athlete import NO_ATHLETE, current_athlete
from src.config import settings
from src.training_sheet import lift_name


def _get_db_connection():
    """Get DuckDB connection and ensure tables exist."""
    conn = duckdb.connect(str(settings.duckdb_path))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS rpe_logs (
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            exercise VARCHAR NOT NULL,
            weight DOUBLE NOT NULL,
            reps INTEGER NOT NULL,
            rpe DOUBLE NOT NULL,
            notes VARCHAR DEFAULT '',
            athlete VARCHAR
        )
        """
    )
    # Rows from older versions have no athlete. They stay stored but are not shown.
    conn.execute("ALTER TABLE rpe_logs ADD COLUMN IF NOT EXISTS athlete VARCHAR")
    return conn


class RPELogInput(BaseModel):
    """Input schema for RPE logging."""

    exercise: str = Field(description="Exercise name (squat, bench, deadlift)")
    weight: float = Field(description="Weight in kg")
    reps: int = Field(description="Number of reps")
    rpe: float = Field(ge=1, le=10, description="RPE scale 1-10")
    notes: str = Field(default="", description="Optional notes")


def set_text(entry: dict) -> str:
    return f"{entry['exercise'].capitalize()} {entry['weight']:g} kg x {entry['reps']} @ RPE {entry['rpe']:g}"


@tool(args_schema=RPELogInput, response_format="content_and_artifact")
def log_rpe(
    exercise: str,
    weight: float,
    reps: int,
    rpe: float,
    notes: str = "",
    config: RunnableConfig = None,
) -> tuple[str, dict | None]:
    """Save a finished set in the RPE log: exercise, weight, reps, RPE. The user has to confirm it before it is saved."""
    if not current_athlete(config):
        return NO_ATHLETE, None
    entry = {"exercise": lift_name(exercise), "weight": weight, "reps": reps, "rpe": rpe, "notes": notes}
    return (
        f"Proposed entry for the RPE log: {set_text(entry)}. "
        "It is NOT saved yet. Tell the user to press 'Write to the log'.",
        {"update": {"kind": "rpe", **entry}},
    )


def save_set(athlete: str, entry: dict) -> str:
    """Save a proposed set. Only the confirm button of the interface calls this."""
    if not athlete:
        return NO_ATHLETE
    conn = _get_db_connection()
    try:
        conn.execute(
            "INSERT INTO rpe_logs (athlete, exercise, weight, reps, rpe, notes) VALUES (?, ?, ?, ?, ?, ?)",
            [athlete, *(entry[k] for k in ("exercise", "weight", "reps", "rpe", "notes"))],
        )
        average, sets = conn.execute(
            """
            SELECT AVG(rpe), COUNT(*) FROM rpe_logs
            WHERE athlete = ? AND LOWER(exercise) = LOWER(?)
            AND timestamp >= CURRENT_TIMESTAMP - INTERVAL 7 DAY
            """,
            [athlete, entry["exercise"]],
        ).fetchone()
    finally:
        conn.close()
    return (
        f"Saved: {set_text(entry)}. Average RPE of the last 7 days for {entry['exercise']}: "
        f"{round(average, 1):g} ({sets} set{'s' if sets != 1 else ''})."
    )


class RPEHistoryInput(BaseModel):
    exercise: str = Field(default="", description="One exercise. Leave empty for all exercises.")
    days: int = Field(default=7, description="How many days back, 7 for a week")


@tool(args_schema=RPEHistoryInput)
def get_rpe_history(
    exercise: str = "", days: int = 7, config: RunnableConfig = None
) -> str:
    """The RPE log: how hard the logged sets of the last days were."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE

    conn = None
    try:
        conn = _get_db_connection()
        result = conn.execute(
            """
            SELECT timestamp, exercise, weight, reps, rpe, notes
            FROM rpe_logs
            WHERE athlete = ? AND (? = '' OR LOWER(exercise) = LOWER(?))
            AND timestamp >= CURRENT_TIMESTAMP - (? * INTERVAL 1 DAY)
            ORDER BY timestamp DESC
            LIMIT 20
            """,
            [athlete, lift_name(exercise), lift_name(exercise), max(1, abs(days))],
        ).fetchall()

        if not result:
            return f"No RPE logs found for the last {days} days."

        lines = [f"RPE History (last {days} days):"]
        for ts, ex, wt, reps, rpe, notes in result:
            line = f"  {ts:%Y-%m-%d}: {ex.capitalize()} {wt:g} kg x {reps} @ RPE {rpe:g}"
            if notes:
                line += f" ({notes})"
            lines.append(line)

        return "\n".join(lines)
    except Exception as e:
        return f"Error retrieving RPE history: {str(e)}"
    finally:
        if conn:
            conn.close()


ALL_TOOLS = [log_rpe, get_rpe_history]
