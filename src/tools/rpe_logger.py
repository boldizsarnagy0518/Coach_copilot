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


@tool(args_schema=RPELogInput)
def log_rpe(
    exercise: str,
    weight: float,
    reps: int,
    rpe: float,
    notes: str = "",
    config: RunnableConfig = None,
) -> str:
    """Save a finished set in the RPE log: exercise, weight, reps, RPE."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE
    if not 1 <= rpe <= 10:
        return f"Error: RPE must be between 1 and 10. You provided: {rpe}"

    conn = None
    try:
        conn = _get_db_connection()
        conn.execute(
            """
            INSERT INTO rpe_logs (athlete, exercise, weight, reps, rpe, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [athlete, lift_name(exercise), weight, reps, rpe, notes],
        )

        result = conn.execute(
            """
            SELECT AVG(rpe) as avg_rpe, COUNT(*) as count
            FROM rpe_logs
            WHERE athlete = ? AND LOWER(exercise) = LOWER(?)
            AND timestamp >= CURRENT_TIMESTAMP - INTERVAL 7 DAY
            """,
            [athlete, lift_name(exercise)],
        ).fetchone()

        avg_rpe = result[0] if result and result[0] else rpe
        count = result[1] if result and result[1] else 1

        return (
            f"Logged: {exercise} {weight}kg x {reps} @ RPE {rpe}\n"
            f"Weekly average RPE for {exercise}: {avg_rpe:.1f} ({count} sets)"
        )
    except Exception as e:
        return f"Error logging RPE: {str(e)}"
    finally:
        if conn:
            conn.close()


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
