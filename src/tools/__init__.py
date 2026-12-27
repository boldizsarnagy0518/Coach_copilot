"""All tools of the assistant."""

from src.config import settings
from src.tools.calculators import ALL_TOOLS as CALCULATOR_TOOLS
from src.tools.calculators import RPE_CHART_TOOLS, calculate_e1rm
from src.tools.knowledge import ALL_TOOLS as KNOWLEDGE_TOOLS
from src.tools.meet_tracker import ALL_TOOLS as MEET_TOOLS
from src.tools.rpe_logger import ALL_TOOLS as RPE_TOOLS
from src.tools.sheets import ALL_TOOLS as SHEETS_TOOLS
from src.tools.web_search import ALL_TOOLS as WEB_TOOLS
from src.tools.youtube import CHANNEL_TOOLS, TRANSCRIPT_TOOLS

ALL_TOOLS = [
    *KNOWLEDGE_TOOLS,
    *SHEETS_TOOLS,
    *RPE_TOOLS,
    *MEET_TOOLS,
    *CALCULATOR_TOOLS,
    *WEB_TOOLS,
    *TRANSCRIPT_TOOLS,
    *CHANNEL_TOOLS,
]


def available_tools(rpe_chart: bool = False) -> list:
    """Tools that can work with the current settings. A shorter list is faster and clearer."""
    tools = ALL_TOOLS
    if not (settings.youtube_api_key and settings.youtube_channel_id and settings.youtube_channel_url):
        tools = [t for t in ALL_TOOLS if t not in CHANNEL_TOOLS]
    if rpe_chart:
        place = tools.index(calculate_e1rm)
        tools = [*tools[:place], *RPE_CHART_TOOLS, *tools[place + 1 :]]
    return tools
