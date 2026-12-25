"""All tools of the assistant."""

from src.config import settings
from src.tools.calculators import ALL_TOOLS as CALCULATOR_TOOLS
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


def available_tools() -> list:
    """Tools that can work with the current settings. A shorter list is faster and clearer."""
    if settings.youtube_api_key and settings.youtube_channel_id and settings.youtube_channel_url:
        return ALL_TOOLS
    return [t for t in ALL_TOOLS if t not in CHANNEL_TOOLS]
