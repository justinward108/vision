from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    discord_token: str
    openai_key: str = ""
    model: str = "gpt-6-luna"
    guild_id: int | None = None
    daily_limit: int = 100
    user_daily_limit: int = 50
    off_topic_threshold: int = 3
    off_topic_window_minutes: int = 10
    off_topic_cooldown_minutes: int = 30
    max_output_tokens: int = 1800
    state_path: Path = Path("state/usage.sqlite3")

    @classmethod
    def from_env(cls):
        guild = os.getenv("DISCORD_GUILD_ID", "").strip()
        result = cls(
            discord_token=os.getenv("DISCORD_TOKEN", "").strip(),
            openai_key=os.getenv("OPENAI_API_KEY", "").strip(),
            model=os.getenv("OPENAI_MODEL", "gpt-6-luna").strip(),
            guild_id=int(guild) if guild else None,
            daily_limit=int(os.getenv("AI_REQUESTS_PER_DAY", "100")),
            user_daily_limit=int(os.getenv("AI_REQUESTS_PER_USER_PER_DAY", "50")),
            off_topic_threshold=int(os.getenv("OFF_TOPIC_THRESHOLD", "3")),
            off_topic_window_minutes=int(os.getenv("OFF_TOPIC_WINDOW_MINUTES", "10")),
            off_topic_cooldown_minutes=int(os.getenv("OFF_TOPIC_COOLDOWN_MINUTES", "30")),
            max_output_tokens=int(os.getenv("OPENAI_MAX_OUTPUT_TOKENS", "1800")),
            state_path=Path(os.getenv("STATE_PATH", "state/usage.sqlite3")),
        )
        if not result.discord_token:
            raise ValueError("Configure DISCORD_TOKEN before starting the bot.")
        if result.daily_limit < 0 or result.user_daily_limit < 0:
            raise ValueError("Request limits must be nonnegative. Zero disables AI requests.")
        if min(result.off_topic_threshold, result.off_topic_window_minutes, result.off_topic_cooldown_minutes) < 1:
            raise ValueError("Off-topic limits and durations must be positive.")
        if not 256 <= result.max_output_tokens <= 4000:
            raise ValueError("OPENAI_MAX_OUTPUT_TOKENS must be between 256 and 4000.")
        return result
