"""Create a local DuckDB file with fictional sample data.

No athlete, competition or result in this file is real.
A database that already has rows is left unchanged.
Usage: uv run python -m src.utils.seed_data
"""

import duckdb
from datetime import datetime, timedelta
from src.config import settings


def seed_database():
    """Fill an empty database with fictional training and competition data."""
    conn = duckdb.connect(str(settings.duckdb_path))

    # Create tables if they don't exist
    conn.execute("""
        CREATE TABLE IF NOT EXISTS rpe_logs (
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            exercise VARCHAR NOT NULL,
            weight DOUBLE NOT NULL,
            reps INTEGER NOT NULL,
            rpe DOUBLE NOT NULL,
            notes VARCHAR DEFAULT ''
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS meet_results (
            meet_date DATE NOT NULL,
            meet_name VARCHAR NOT NULL,
            weight_class VARCHAR,
            squat DOUBLE,
            bench DOUBLE,
            deadlift DOUBLE,
            total DOUBLE,
            place INTEGER,
            notes VARCHAR DEFAULT ''
        )
    """)

    # Check if we already have data
    rpe_count = conn.execute("SELECT COUNT(*) FROM rpe_logs").fetchone()[0]
    meet_count = conn.execute("SELECT COUNT(*) FROM meet_results").fetchone()[0]

    if rpe_count > 0 or meet_count > 0:
        print(
            f"Database already has data (RPE: {rpe_count}, Meets: {meet_count}). Skipping seed."
        )
        conn.close()
        return

    print("Seeding database with fictional sample data...")

    # ==================== RPE LOGS ====================
    # Invented, round numbers. Dates are relative so the 7-day history has rows.
    now = datetime.now()
    note = "Fictional sample"

    rpe_data = [
        (now - timedelta(days=5), "squat", 100.0, 5, 6.0, note),
        (now - timedelta(days=5), "squat", 110.0, 3, 7.0, note),
        (now - timedelta(days=3), "bench press", 50.0, 5, 6.0, note),
        (now - timedelta(days=3), "bench press", 55.0, 3, 7.0, note),
        (now - timedelta(days=1), "deadlift", 150.0, 5, 6.0, note),
        (now - timedelta(days=1), "deadlift", 160.0, 3, 7.0, note),
    ]

    for ts, exercise, weight, reps, rpe, notes in rpe_data:
        conn.execute(
            "INSERT INTO rpe_logs (timestamp, exercise, weight, reps, rpe, notes) VALUES (?, ?, ?, ?, ?, ?)",
            [ts, exercise, weight, reps, rpe, notes],
        )

    print(f"  Added {len(rpe_data)} RPE log entries")

    # ==================== MEET RESULTS ====================
    # These competitions do not exist.
    meet_data = [
        ("2001-01-01", "Fictional Open 1", "83kg", 100.0, 50.0, 150.0, 300.0, 3, note),
        ("2002-01-01", "Fictional Open 2", "83kg", 110.0, 55.0, 165.0, 330.0, 2, note),
        ("2003-01-01", "Fictional Open 3", "83kg", 120.0, 60.0, 180.0, 360.0, 1, note),
    ]

    for meet_date, name, wc, sq, bn, dl, total, placing, notes in meet_data:
        conn.execute(
            """INSERT INTO meet_results 
               (meet_date, meet_name, weight_class, squat, bench, deadlift, total, place, notes) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [meet_date, name, wc, sq, bn, dl, total, placing, notes],
        )

    print(f"  Added {len(meet_data)} competition results")

    conn.close()
    print("\nDatabase seeded successfully!")
    print(f"   Location: {settings.duckdb_path}")


if __name__ == "__main__":
    seed_database()
