"""Search in the user's own files: video transcripts, notes, rulebooks and uploads."""

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from src.athlete import NO_ATHLETE, current_athlete
from src.rag import search


class KnowledgeInput(BaseModel):
    query: str = Field(description="The full question, in the language of the user")


@tool(args_schema=KnowledgeInput, response_format="content_and_artifact")
def search_knowledge(query: str, config: RunnableConfig = None) -> tuple[str, dict | None]:
    """Search the coaching videos, notes and rulebooks. For every how, why, what does it mean, technique, rule or video question. Technika, videó, szabály, mit jelent, mit tegyek."""
    if not current_athlete(config):
        return NO_ATHLETE, None
    uploads = config["configurable"].get("uploads")
    found = search(query)
    if uploads:
        found = sorted([*search(query, uploads), *found], key=lambda x: -x[1])[:3]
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
    # Repeated after the passages: a small model otherwise loses the question and its language.
    question = config["configurable"].get("question") or query
    task = (
        f"Question: {question}\nAnswer in the language of this question, in at most three short "
        "sentences. Use only the passage that fits it. If none fits, say that the files have no answer."
    )
    return "\n\n".join([*passages, task]), {"sources": lines}


ALL_TOOLS = [search_knowledge]
