"""The guide is reference material. Its facilitator instructions are not bot policy."""
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
TOOLS = json.loads((DATA / "tools.json").read_text(encoding="utf-8"))
EXERCISES = json.loads((DATA / "exercises.json").read_text(encoding="utf-8"))
PROGRAMS = json.loads((DATA / "programs.json").read_text(encoding="utf-8"))
APPROACHES = json.loads((DATA / "approaches.json").read_text(encoding="utf-8"))
PROBLEMS = json.loads((DATA / "problems.json").read_text(encoding="utf-8"))
WORKSHEETS = json.loads((DATA / "worksheets.json").read_text(encoding="utf-8"))
WORKSHEET_FORMS = json.loads((DATA / "worksheet_forms.json").read_text(encoding="utf-8"))
BY_ID = {tool["id"]: tool for tool in TOOLS}
APPROACHES_BY_ID = {approach["id"]: approach for approach in APPROACHES}
PROBLEMS_BY_ID = {problem["id"]: problem for problem in PROBLEMS}
WORKSHEETS_BY_ID = {sheet["id"]: sheet for sheet in WORKSHEETS}
WORKSHEET_FORMS_BY_ID = {form["id"]: form for form in WORKSHEET_FORMS}
FORMS_BY_WORKSHEET = {form["worksheet_id"]: form for form in WORKSHEET_FORMS}
DISCIPLINES = sorted({sheet["discipline"] for sheet in WORKSHEETS})


def find_tools(query: str) -> list[dict]:
    query = query.strip().casefold()
    if query.upper() in BY_ID:
        return [BY_ID[query.upper()]]
    return [tool for tool in TOOLS if any(query in value.casefold()
            for value in [tool["name"], *tool.get("approaches", []), *tool.get("aliases", [])])]


def tools_for_problem(problem_id: str) -> list[dict]:
    return [tool for tool in TOOLS if problem_id in tool.get("problems", [])]


def tools_for_approach(approach_id: str) -> list[dict]:
    wanted = approach_id.strip().casefold()
    return [tool for tool in TOOLS
            if any(a.casefold() == wanted for a in tool.get("approaches", []))]


def find_approach(query: str) -> list[dict]:
    query = query.strip().casefold()
    if not query:
        return []
    exact = [a for a in APPROACHES if a["id"].casefold() == query]
    if exact:
        return exact
    return [a for a in APPROACHES
            if query in a["id"].casefold() or query in a["name"].casefold()]


def find_worksheets(search: str = "", discipline: str = "") -> list[dict]:
    query = search.strip().casefold()
    discipline = discipline.strip().casefold()
    results = []
    for sheet in WORKSHEETS:
        if discipline and sheet["discipline"].casefold() != discipline:
            continue
        if query.upper() == sheet["id"]:
            results.append(sheet)
            continue
        if not query:
            results.append(sheet)
            continue
        haystacks = [sheet["name"], sheet["discipline"], sheet["source_name"],
                     *sheet.get("topics", []), sheet["description"]]
        if any(query in value.casefold() for value in haystacks):
            results.append(sheet)
    return results


def form_for_worksheet(worksheet_id: str) -> dict | None:
    return FORMS_BY_WORKSHEET.get(worksheet_id)


def worksheet_card(sheet: dict) -> str:
    topics = ", ".join(sheet.get("topics", []))
    tools = [BY_ID[tool_id] for tool_id in sheet.get("tool_ids", []) if tool_id in BY_ID]
    related = ""
    if tools:
        related = "\n\n**Related skills & tools**\n" + "\n".join(
            f"**{tool['id']}** {tool['name']}" for tool in tools)
    return (
        f"**{sheet['id']} · {sheet['name']}**\n{sheet['description']}\n\n"
        f"**Discipline:** {sheet['discipline']} · **Topics:** {topics}\n"
        f"**Access:** {sheet['access']}{related}\n\n"
        f"[{sheet['source_name']}]({sheet['source_url']})\n"
        "Use `/exercise` with a related tool ID to walk through it step by step."
    )


def problem_intro(problem: dict) -> str:
    return f"**{problem['name']}**\n{problem['description']}"


def match_problems(text: str) -> list[tuple[dict, int]]:
    """Score problems against free text. A direct id/name/alias match scores
    far above a keyword hit, so an exact choice always wins. Keyword hits are
    word-boundary matches, so 'mad' does not match 'made'. Returns matches
    with a score above zero, best first."""
    normalized = text.strip().casefold()
    scored = []
    for problem in PROBLEMS:
        score = 0
        if normalized in {problem["id"], problem["name"].casefold(),
                          *[alias.casefold() for alias in problem["aliases"]]}:
            score += 100
        elif normalized and any(normalized in value.casefold() for value in
                                [problem["name"], *problem["aliases"]]):
            score += 50
        hits = 0
        for keyword in problem["keywords"]:
            if re.search(r"\b" + re.escape(keyword.casefold()) + r"\b", normalized):
                hits += 1
        score += hits
        if score:
            scored.append((problem, score))
    scored.sort(key=lambda item: (-item[1], item[0]["name"]))
    return scored


def approach_card(approach: dict) -> str:
    links = "\n".join(f"[{source['title']}]({source['url']})" for source in approach["sources"])
    qualities = "\n".join(f"• {quality}" for quality in approach["qualities"])
    return (
        f"**Approach: {approach['name']}**\n{approach['description']}\n\n"
        f"**Qualities**\n{qualities}\n\n{links}\n\n"
        "Use the button below to browse its skills and tools, or `/faq` for the full saved answer."
    )


def _approach_facts(tool: dict) -> str:
    blocks = []
    for approach_id in tool.get("approaches", ["General"]):
        approach = APPROACHES_BY_ID.get(approach_id)
        if approach is None:
            blocks.append(f"**Approach: {approach_id}**")
            continue
        qualities = "; ".join(approach["qualities"])
        blocks.append(
            f"**Approach: {approach['name']}**\n{approach['description']}\n"
            f"Qualities: {qualities}"
        )
    return "\n\n".join(blocks)


def tool_card(tool: dict) -> str:
    return (
        f"**{tool['id']} · {tool['name']}**\n{tool['description']}\n\n"
        f"{_approach_facts(tool)}\n\n"
        "Approach links are discovery aids, not exclusive ownership.\n\n"
        f"**Cautions**\n{tool['caution']}\n\n"
        f"[Original resource]({tool['source_url']})\n"
        "Use `/exercise` for optional neutral prompts or `/worksheet` to look for a form."
    )
