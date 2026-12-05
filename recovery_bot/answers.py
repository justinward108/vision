"""Stateless, source-checked OpenAI Responses API integration."""
import asyncio
from datetime import datetime, timezone
import ipaddress
import json
import re
from urllib.parse import urlparse

import aiohttp

from .budget import Budget
from .catalog import PROGRAMS, TOOLS
from .config import Settings
from .faq import saved_answer
from .policy import EMERGENCY_MESSAGE, HEALTH_DOMAINS, INFORMATION_DOMAINS, OFF_TOPIC_MESSAGE, SYSTEM_PROMPT, TOPIC_PROMPT, possible_emergency


class AnswerUnavailable(Exception):
    pass


def split_answer(text: str, limit: int = 1800) -> list[str]:
    """Keep complete citation links together across Discord messages."""
    chunks = []
    while len(text) > limit:
        boundary = text.rfind(" ", 0, limit + 1)
        if boundary < limit // 2:
            boundary = limit
        for match in re.finditer(r"\[[^\]\n]+\]\(https://[^\s)]+\)", text):
            if match.start() < boundary < match.end():
                boundary = match.start()
                break
        if boundary == 0:
            raise AnswerUnavailable("A source link is too long to display. Please narrow the lookup.")
        chunks.append(text[:boundary].rstrip())
        text = text[boundary:].lstrip()
    if text:
        chunks.append(text)
    return chunks


def allowed_source(url: str, resource_search: bool = False, program_sources: bool = True) -> bool:
    try:
        parsed = urlparse(url)
        host = parsed.hostname or ""
        if parsed.scheme != "https" or parsed.username or parsed.password:
            return False
        if resource_search:
            # Local providers vary by country. The answer policy requires first-party
            # providers and explicit uncertainty about dispatch policies.
            try:
                ipaddress.ip_address(host)
                return False
            except ValueError:
                return bool(host and "." in host and not parsed.port and not host.endswith(".local"))
        domains = INFORMATION_DOMAINS if program_sources else HEALTH_DOMAINS
        return any(host == domain or host.endswith("." + domain) for domain in domains)
    except ValueError:
        return False


def cited_answer(response: dict, resource_search: bool = False, program_sources: bool = True) -> str:
    if response.get("status") != "completed":
        raise AnswerUnavailable("The source lookup did not finish. Please try a shorter question.")
    searched = any(item.get("type") == "web_search_call" for item in response.get("output", []))
    if not searched:
        raise AnswerUnavailable("I could not verify sources for an answer.")
    paragraphs = []
    citation_count = 0
    source_urls = {
        source.get("url")
        for item in response.get("output", [])
        if item.get("type") == "web_search_call"
        for source in item.get("action", {}).get("sources", [])
    }
    for item in response.get("output", []):
        if item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if part.get("type") != "output_text":
                continue
            text = part.get("text", "")
            citations = [a for a in part.get("annotations", []) if a.get("type") == "url_citation"]
            cited_urls = {citation.get("url") for citation in citations}
            for url in re.findall(r"https?://[^\s<>\"']+", text):
                if url.rstrip(").,;]") not in cited_urls:
                    raise AnswerUnavailable("An unverified link appeared in this answer.")
            for citation in sorted(citations, key=lambda c: c.get("start_index", 0), reverse=True):
                url = citation.get("url", "")
                start, end = citation.get("start_index"), citation.get("end_index")
                if url not in source_urls or not allowed_source(url, resource_search, program_sources) or not isinstance(start, int) or not isinstance(end, int):
                    raise AnswerUnavailable("A source could not be verified for this answer.")
                if not 0 <= start < end <= len(text):
                    raise AnswerUnavailable("A citation could not be verified for this answer.")
                # Use actual API citation annotations, never a model-invented source list.
                label = urlparse(url).hostname
                safe_url = url.replace("(", "%28").replace(")", "%29")
                text = text[:start] + f"[{label}]({safe_url})" + text[end:]
                citation_count += 1
            paragraphs.append(text)
    if not citation_count:
        raise AnswerUnavailable("I could not find a cited answer. Try the original sources or a more specific question.")
    answer = "\n\n".join(paragraphs).strip()
    if not answer or len(answer) > 12000:
        raise AnswerUnavailable("The answer was too long to deliver safely. Please narrow the question.")
    return answer


class AnswerService:
    def __init__(self, settings: Settings, budget: Budget, session: aiohttp.ClientSession):
        self.settings = settings
        self.budget = budget
        self.session = session
        self.slots = asyncio.Semaphore(2)

    async def request_response(self, body: dict) -> dict:
        try:
            async with self.session.post(
                "https://api.openai.com/v1/responses",
                json=body,
                headers={"Authorization": f"Bearer {self.settings.openai_key}"},
                timeout=aiohttp.ClientTimeout(total=90),
            ) as response:
                if response.status != 200:
                    # Upstream bodies may echo private text. Never log them.
                    raise AnswerUnavailable("The information service is unavailable. This question counted toward today's bot limit.")
                return await response.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
            raise AnswerUnavailable("The lookup could not finish. This question counted toward today's bot limit.") from error

    async def classify_topic(self, question: str) -> str:
        response = await self.request_response({
            "model": self.settings.model,
            "reasoning": {"effort": "none"},
            "store": False,
            "instructions": TOPIC_PROMPT,
            "input": question,
            "max_output_tokens": 128,
            "text": {"format": {
                "type": "json_schema", "name": "vision_topic", "strict": True,
                "schema": {
                    "type": "object", "additionalProperties": False,
                    "properties": {"route": {"type": "string", "enum": ["on_topic", "off_topic", "unclear", "urgent"]}},
                    "required": ["route"],
                },
            }},
        })
        text = "".join(
            part.get("text", "") for item in response.get("output", [])
            if item.get("type") == "message" for part in item.get("content", [])
            if part.get("type") == "output_text"
        )
        try:
            route = json.loads(text)["route"]
        except (ValueError, KeyError, TypeError) as error:
            raise AnswerUnavailable("I could not check the question's topic. Please try again.") from error
        if response.get("status") != "completed" or not isinstance(route, str) or route not in {"on_topic", "off_topic", "unclear", "urgent"}:
            raise AnswerUnavailable("I could not check the question's topic. Please try again.")
        return route

    async def answer(self, user_id: int, question: str, kind: str = "information") -> str:
        if possible_emergency(question):
            return EMERGENCY_MESSAGE
        if not question.strip() or len(question) > 1500:
            raise AnswerUnavailable("Please use a question of 1–1500 characters.")
        if kind not in {"information", "medication", "worksheet", "resources"}:
            raise ValueError("Unknown information request type")
        local = saved_answer(question, kind)
        if local is not None:
            return local
        if not self.settings.openai_key:
            raise AnswerUnavailable("Researched answers are awaiting an API key from the bot owner. Saved FAQs, the tool library and exercises are available.")
        resource_search = kind == "resources"
        program_sources = kind != "medication"
        tool = {"type": "web_search", "search_context_size": "low"}
        if not resource_search:
            domains = INFORMATION_DOMAINS if program_sources else HEALTH_DOMAINS
            tool["filters"] = {"allowed_domains": domains}
        tool_index = "\n".join(f"{t['id']} {t['name']} {t['source_url']}" for t in TOOLS)
        instructions = SYSTEM_PROMPT + "\n\nTool references from the supplied guide\n" + tool_index
        program_index = "\n".join(
            f"{program['name']} ({', '.join(program['aliases'])}) {program['url']}" for program in PROGRAMS
        )
        instructions += "\n\nOfficial recovery-program starting points\n" + program_index
        body = {
            "model": self.settings.model,
            "reasoning": {"effort": "low"},
            "store": False,
            "instructions": instructions,
            "input": f"Request category: {kind}\nCurrent UTC date: {datetime.now(timezone.utc).date()}\nUser request: {question}",
            "tools": [tool],
            "tool_choice": "required",
            "max_tool_calls": 2,
            "include": ["web_search_call.action.sources"],
            "max_output_tokens": self.settings.max_output_tokens,
        }
        async with self.slots:
            await asyncio.to_thread(self.budget.reserve, user_id)
            route = await self.classify_topic(question)
            if route == "urgent":
                return EMERGENCY_MESSAGE
            if route == "off_topic":
                cooled_down = await asyncio.to_thread(self.budget.record_off_topic, user_id)
                if cooled_down:
                    return OFF_TOPIC_MESSAGE + f"\nRepeated off-topic requests have paused your AI questions for {self.settings.off_topic_cooldown_minutes} minutes. The tool library and exercises remain available."
                return OFF_TOPIC_MESSAGE
            if route == "unclear":
                return "Could you clarify how your question relates to recovery, mental health, medications, treatment, tools or related resources?"
            data = await self.request_response(body)
        return cited_answer(data, resource_search, program_sources)
