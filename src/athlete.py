"""Who the current request belongs to.

The app puts the logged-in athlete into the run configuration. Tools read it
from there. It is not a tool argument, so the model can neither see nor set it.
"""

from langchain_core.runnables import RunnableConfig

NO_ATHLETE = "Error: no athlete is logged in, so this tool did not run."


def run_config(athlete: str, uploads=None, question: str = "") -> dict:
    """Configuration for one request of the logged-in athlete."""
    return {"configurable": {"athlete": athlete, "uploads": uploads, "question": question}}


def current_athlete(config: RunnableConfig | None) -> str:
    """Name of the logged-in athlete, or an empty string."""
    name = ((config or {}).get("configurable") or {}).get("athlete")
    return name.strip() if isinstance(name, str) else ""
