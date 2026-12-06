"""Source-checked static answers. Never cache users' questions or model output."""
from datetime import date, datetime, timezone
import json
import re
import unicodedata

from .catalog import DATA, TOOLS, BY_ID, tool_card

FAQS = json.loads((DATA / "faqs.json").read_text(encoding="utf-8"))


def normalize_question(question: str) -> str:
    text = unicodedata.normalize("NFKC", question).casefold().replace("’", "'")
    text = re.sub(r"\s+", " ", text).strip().rstrip("?.! ")
    return text.replace("what's ", "what is ", 1) if text.startswith("what's ") else text


def current_entry(entry: dict, today: date) -> bool:
    age = (today - date.fromisoformat(entry["reviewed_on"])).days
    return 0 <= age < entry["review_after_days"]


def render_faq(entry: dict) -> str:
    links = "\n".join(f"[{source['title']}]({source['url']})" for source in entry["sources"])
    return (
        f"**{entry['question']}**\n\n{entry['answer']}\n\n{links}\n\n"
        f"Source-checked {entry['reviewed_on']} · Saved FAQ · No AI lookup used."
    )


def saved_answer(question: str, kind: str = "information", today: date | None = None) -> str | None:
    if kind != "information":
        return None
    today = today or datetime.now(timezone.utc).date()
    normalized = normalize_question(question)
    for entry in FAQS:
        aliases = [entry["question"], *entry["aliases"]]
        if any(normalize_question(alias) == normalized for alias in aliases):
            return render_faq(entry) if current_entry(entry, today) else None

    # Whole-query matches only. Extra requests or personal context must go through
    # the ordinary scope and source checks, even if they contain a known tool name.
    tool_query = normalized
    for prefix in ("what is ", "what are ", "explain ", "define ", "tell me about "):
        if tool_query.startswith(prefix):
            tool_query = tool_query[len(prefix):].removeprefix("the ")
            break
    aliases = {
        "thought record": "T21", "cbt thought record": "T21", "thought diary": "T21",
        "abc exercise": "T19", "smart abc": "T19", "dents": "T11", "dear man": "T37",
    }
    if tool_query in aliases:
        return tool_card(BY_ID[aliases[tool_query]])
    for tool in TOOLS:
        if tool_query in {tool["id"].casefold(), tool["name"].casefold(), *[normalize_question(a) for a in tool.get("aliases", [])]}:
            return tool_card(tool)
    return None
