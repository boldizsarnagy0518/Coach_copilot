"""Search in the user's own files: video transcripts, notes, rulebooks and uploads."""

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from src.rag import search


class KnowledgeInput(BaseModel):
    query: str = Field(description="The full question, in the language of the user")


@tool(args_schema=KnowledgeInput, response_format="content_and_artifact")
def search_knowledge(query: str, config: RunnableConfig = None) -> tuple[str, dict | None]:
    """Search the coaching video transcripts, notes and rulebooks. Use it for technique, cues, rules, definitions and what a video says."""
    uploads = ((config or {}).get("configurable") or {}).get("uploads")
    found = search(query)
    if uploads:
        found = sorted([*search(query, uploads), *found], key=lambda x: -x[1])[:4]
    if not found:
        return "No passage found. Say that the user's files have no answer to this.", None

    passages, lines = [], []
    for number, (doc, score) in enumerate(found, 1):
        title, place = doc.metadata["source"], doc.metadata.get("place", "")
        passages.append(f"[{number}] {title}{f', {place}' if place else ''}\n{doc.page_content}")
        lines.append(
            {
                "kind": doc.metadata.get("kind", "upload"),
                "title": title,
                "place": place,
                "text": doc.page_content,
                "score": round(score, 2),
            }
        )
    return "\n\n".join(passages), {"sources": lines}


ALL_TOOLS = [search_knowledge]
