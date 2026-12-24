"""Meet results tracker with DuckDB persistence."""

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


@tool(args_schema=MeetResultInput)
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
) -> str:
    """Record a competition/meet result."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE

    conn = None
    try:
        total = squat + bench + deadlift

        conn = _get_db_connection()
        previous_best = conn.execute(
            "SELECT MAX(total) FROM meet_results WHERE athlete = ?", [athlete]
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO meet_results
            (athlete, meet_date, meet_name, weight_class, squat, bench, deadlift, total, place, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [athlete, meet_date, meet_name, weight_class, squat, bench, deadlift, total, placing, notes],
        )

        result_msg = (
            f"Recorded: {meet_name} ({meet_date})\n"
            f"  Squat: {squat}kg | Bench: {bench}kg | Deadlift: {deadlift}kg\n"
            f"  Total: {total}kg"
        )

        if weight_class:
            result_msg += f" @ {weight_class}"
        if placing > 0:
            result_msg += f" | Placing: {placing}"

        if previous_best:
            diff = total - previous_best
            if diff > 0:
                result_msg += f"\nPR! +{diff}kg over previous best"
            elif diff < 0:
                result_msg += f"\n{abs(diff)}kg below previous best"

        return result_msg
    except Exception as e:
        return f"Error recording meet result: {str(e)}"
    finally:
        if conn:
            conn.close()


@tool
def get_pr_history(lift: str = "", config: RunnableConfig = None) -> str:
    """All competitions (versenyek): records (PR) for each lift, and how the total changed."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE

    conn = None
    try:
        conn = _get_db_connection()
        result = conn.execute(
            """
            SELECT meet_date, meet_name, squat, bench, deadlift, total
            FROM meet_results
            WHERE athlete = ?
            ORDER BY meet_date ASC
            """,
            [athlete],
        ).fetchall()

        if not result:
            return "No competition results recorded yet."

        lines = ["Competition PR History:"]
        best = {"squat": 0, "bench": 0, "deadlift": 0, "total": 0}
        wanted = [name for name in best if name in lift.lower()] or list(best)

        for meet_date, meet_name, *numbers in result:
            prs = []
            for name, value in zip(best, numbers):
                if value and value > best[name]:
                    best[name] = value
                    if name in wanted:
                        prs.append(f"{name.title()} {value}kg")
            if prs:
                lines.append(f"  {meet_date} - {meet_name}: {', '.join(prs)}")

        lines.append("\nCurrent All-Time PRs:")
        lines.append("  " + " | ".join(f"{n.title()}: {best[n]}kg" for n in wanted))

        return "\n".join(lines)
    except Exception as e:
        return f"Error retrieving PR history: {str(e)}"
    finally:
        if conn:
            conn.close()


@tool
def compare_to_competition(meet_name: str = "", config: RunnableConfig = None) -> str:
    """The latest competition (legutóbbi verseny), or a named one: lifts, total and place."""
    athlete = current_athlete(config)
    if not athlete:
        return NO_ATHLETE

    conn = None
    try:
        conn = _get_db_connection()

        result = conn.execute(
            """
            SELECT meet_date, meet_name, squat, bench, deadlift, total, weight_class, place
            FROM meet_results
            WHERE athlete = ? AND LOWER(meet_name) LIKE LOWER(?)
            ORDER BY meet_date DESC
            LIMIT 1
            """,
            [athlete, f"%{meet_name}%"],
        ).fetchone()

        if not result:
            return "No competition results found for comparison."

        date, name, sq, bn, dl, total, wc, placing = result
        lines = [
            f"Last Competition: {name} ({str(date)[:10]})",
            f"  Weight Class: {wc or 'Unknown'}",
            f"  Results: Squat {sq}kg | Bench {bn}kg | Deadlift {dl}kg",
            f"  Total: {total}kg" + (f" | Place: {placing}" if placing else ""),
            "",
            "Use get_rpe_history() to compare current training readiness.",
        ]
        return "\n".join(lines)
    except Exception as e:
        return f"Error comparing to competition: {str(e)}"
    finally:
        if conn:
            conn.close()


ALL_TOOLS = [record_meet_result, get_pr_history, compare_to_competition]
