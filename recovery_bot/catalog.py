"""The guide is reference material. Its facilitator instructions are not bot policy."""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
TOOLS = json.loads((DATA / "tools.json").read_text(encoding="utf-8"))
EXERCISES = json.loads((DATA / "exercises.json").read_text(encoding="utf-8"))
PROGRAMS = json.loads((DATA / "programs.json").read_text(encoding="utf-8"))
BY_ID = {tool["id"]: tool for tool in TOOLS}


def find_tools(query: str) -> list[dict]:
    query = query.strip().casefold()
    if query.upper() in BY_ID:
        return [BY_ID[query.upper()]]
    return [tool for tool in TOOLS if any(query in value.casefold()
            for value in [tool["name"], *tool.get("approaches", []), *tool.get("aliases", [])])]


def tool_card(tool: dict) -> str:
    return (
        f"**{tool['id']} · {tool['name']}**\n{tool['description']}\n\n"
        f"**Approaches:** {', '.join(tool.get('approaches', ['General']))} (associations, not exclusive ownership)\n\n"
        f"**Cautions**\n{tool['caution']}\n\n"
        f"[Original resource]({tool['source_url']})\n"
        "Use `/exercise` for optional neutral prompts or `/worksheet` to look for a form."
    )
