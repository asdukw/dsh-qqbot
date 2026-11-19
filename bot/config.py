"""Configuration loading and model/client factories."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from admins import parse_admin_ids
from content_policy import SAFE_PROMPT
from daily import DailySettings
from dsh_client import DSHClient, DSHConfig
from llm import LLMClient, LLMConfig
from log_context import get_logger
from models import ModelRecord, ModelRegistry, dsh_effort
from onebot import OneBotConfig
from proactive import DEFAULT_PROMPT, ProactiveSettings
from prompt import PLAIN_TEXT_PROMPT
from story.models import StorySettings
from video.video_resolver import VideoSettings

log = get_logger("qqbot")
TZ = ZoneInfo("Asia/Shanghai")

# Model selection and parameters live in the registry; these env vars are ignored.
LEGACY_MODEL_ENV = (
    "LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL",
    "DSH_PROVIDER", "DSH_MODEL", "DSH_MAX_TOKENS",
)


@dataclass
class OneBotSection(OneBotConfig):
    """TOML section; the same shape OneBotWSClient consumes."""


@dataclass
class BotSection:
    reply_private: bool = True
    reply_group_at: bool = False
    history_turns: int = 24
    max_history_chars: int = 12000
    max_reply_chars: int = 1200
    max_input_chars: int = 4000
    lore_max_chars: int = 4000
    greeting_on_first_chat: bool = False
    notify_errors: bool = True
    error_message: str = "（我这边网络或模型出了点问题，等一下再试）"
    # Non-@ group messages kept per group and handed to the model on the next @.
    group_context_messages: int = 30
    group_context_chars: int = 3000
    # Recent group images attached to the next reply (the model cannot see them
    # once their message has scrolled into the text-only context window).
    group_context_images: int = 2
    # Fetch the quoted/replied message and fold its images (and a text excerpt)
    # into the turn so the model can see what was quoted.
    quoted_message_context: bool = True
    # Bursts of direct messages are merged into one turn. The short initial
    # window catches double-sends; later messages arriving during generation
    # are merged into the next turn instead of each starting a model call.
    coalesce_seconds: float = 0.4
    coalesce_max_messages: int = 10
    coalesce_max_chars: int = 12000
    # Proactive replies give up after this wait. Scheduled tasks and daily
    # reports keep waiting because dropping them would lose user-visible work.
    background_queue_timeout: float = 3.0
    # Privileged QQ numbers (ADMIN_QQ_IDS, comma/space separated).
    admin_qq_ids: tuple[int, ...] = ()
    # Heuristic proactive group replies (see [bot.proactive]).
    proactive: ProactiveSettings = field(default_factory=ProactiveSettings)


@dataclass
class PathsSection:
    character: str = "/etc/qqbot/character.json"
    database: str = "/var/lib/qqbot/memory.db"
    # Shared with the DSH user-profile plugin (USER_PROFILE_DB).
    profile_db: str = "/var/lib/qqbot/dsh-state/profile.db"


@dataclass
class LLMSection:
    # Fallback thin client only (DSH disabled). Model, endpoint and limits come
    # from the registry; these are transport/sampling knobs DSH does not expose.
    temperature: float = 1.0
    timeout: float = 60.0


@dataclass
class DSHSection:
    enabled: bool = True
    home: str = "/var/lib/qqbot/dsh-home"
    workspace: str = "/var/lib/qqbot/dsh-workspace"
    profile: str = "qqbot"
    request_timeout: float = 120.0
    # "placeholder" saves originals under workspace and sends a text
    # description/path; "inline" keeps the old ACP image-block behavior.
    image_mode: str = "placeholder"
    image_dir: str = "images"
    image_caption: bool = True
    caption_prompt: str = (
        "用一两句中文客观描述这张图片；其中有文字就照抄关键文字。只输出描述。"
    )
    image_max_bytes: int = 8 * 1024 * 1024
    image_keep_days: int = 14
    image_max_files: int = 1000
    # Optional vision captions must never hold a reply hostage: they run in
    # parallel per image, with a short per-call timeout and one attempt.
    image_caption_timeout: float = 15.0
    image_prepare_timeout: float = 30.0
    # DSH session rotation. Generation 0 keeps the historical session id;
    # later generations append -gN. Old JSONL files are never deleted.
    session_rotate_idle_hours: float = 24.0
    session_rotate_idle_hours_private: float = 168.0
    session_rotate_max_hours: float = 0.0
    session_rotate_max_messages: int = 0
    session_rotate_daily_hour: int = 4



@dataclass
class ModelsSection:
    # SQLite registry keyed by (provider, model_id): the only model configuration.
    database: str = "/var/lib/qqbot/models.db"
    patch: str = "/var/lib/qqbot/dsh-state/models.patch.json"


@dataclass
class CardsSection:
    # SQLite character-card library; the active row is loaded at runtime.
    database: str = "/var/lib/qqbot/characters.db"
    # Legacy single-card file: imported when the library is empty. While this
    # card stays active its mtime is watched, so editing it still hot-reloads.
    bootstrap: str = "/etc/qqbot/character.json"


@dataclass
class StickersSection:
    # Learned 表情包 library. Only images QQ marks as stickers are collected,
    # and only from group chats.
    database: str = "/var/lib/qqbot/stickers.db"
    directory: str = "/var/lib/qqbot/stickers"
    collect: bool = True
    max_per_hour: int = 20  # per group
    max_bytes: int = 8 * 1024 * 1024
    # Oldest/least-used stickers are dropped beyond this many.
    max_stored: int = 500
    # Hamming distance at which a 64-bit dHash counts as the same picture.
    phash_distance: int = 4
    # Sending: the model asks with a trailing "[表情: ...]" line.
    send: bool = True
    send_cooldown_seconds: int = 60
    max_sends_per_hour: int = 10


@dataclass
class FeedsSection:
    # RSS/Atom subscriptions (Bilibili via a configurable RSSHub mirror).
    enabled: bool = True
    database: str = "/var/lib/qqbot/feeds.db"
    rsshub_base: str = "https://rsshub.liumingye.cn"
    check_seconds: int = 300
    max_new: int = 5
    max_subs: int = 50


@dataclass
class VoiceSection:
    # TTS voice replies; the model asks with a trailing "[语音]".
    # provider=edge uses `voice` as an edge-tts name; provider=fish uses it as
    # the Fish Audio reference_id (see /model on api.fish.audio).
    enabled: bool = True
    provider: str = "edge"
    voice: str = "zh-CN-XiaoxiaoNeural"
    rate: str = "+0%"
    # fish (s2.1-pro-free) and stepfun (stepaudio-2.5-tts) read `voice` as
    # their own reference id / voice id.
    model: str = "stepaudio-3-tts"
    api_key_env: str = "STEPFUN_API_KEY"
    base_url: str = "https://api.stepfun.com"
    instruction: str = ""
    speed: float = 1.0
    # Chance to voice a short proactive reply the model did not mark [语音].
    probability: float = 0.25
    # 0 = no extra cap (provider limit is 1000); >0 limits the spoken text.
    max_chars: int = 0
    cooldown_seconds: int = 30
    # 面板在线切换的音色覆盖值；每次语音回复前重读，无需重启。
    state_file: str = "/var/lib/qqbot/voice-state.json"
    # 面板可配置的发送概率覆盖值；缺省沿用上面的 probability。
    probability_file: str = "/var/lib/qqbot/voice-probability.json"


@dataclass
class MemorySection:
    """Long-term daily/user memory consolidation."""

    enabled: bool = True  # consolidate memory by default
    database: str = ""  # ignored; memory.db is the evidence layer
    archive_on_rotation: bool = True
    daily_hour: int = 4
    check_seconds: int = 300
    backfill_days: int = 0
    retention_days: int = 365
    sample_messages: int = 200
    max_input_chars: int = 12000
    max_output_tokens: int = 1600
    # 提取请求的 prompt 很长，聊天用的超时对它太紧。
    timeout: float = 120.0


@dataclass
class TasksSection:
    # Admin-created scheduled messages; semantic parsing uses the thin client.
    database: str = "/var/lib/qqbot/tasks.db"
    enabled: bool = True
    check_seconds: int = 20
    max_tasks: int = 50
    max_per_chat: int = 10


@dataclass(frozen=True)
class DailySection(DailySettings):
    # Daily recap sent after the day ends; stats come from memory.db, the
    # commentary from the thin client in the active card's voice.
    enabled: bool = True
    database: str = "/var/lib/qqbot/daily.db"


@dataclass
class ApprovalSection:
    # Friend/group request inbox. The bot stores incoming OneBot "request"
    # events; the admin UI queues decisions and the bot executes them.
    enabled: bool = True
    database: str = "/var/lib/qqbot/approvals.db"
    check_seconds: float = 3.0


@dataclass
class UsageSection:
    # Token ledger + per-message analytics used by the admin UI.
    database: str = "/var/lib/qqbot/usage.db"
    retention_days: int = 90
    event_retention_days: int = 90
    # Per-conversation daily allowance; 0 disables the model-call circuit breaker.
    daily_token_limit: int = 0


@dataclass
class AppConfig:
    onebot: OneBotSection = field(default_factory=OneBotSection)
    llm: LLMSection = field(default_factory=LLMSection)
    dsh: DSHSection = field(default_factory=DSHSection)
    usage: UsageSection = field(default_factory=UsageSection)
    models: ModelsSection = field(default_factory=ModelsSection)
    cards: CardsSection = field(default_factory=CardsSection)
    stickers: StickersSection = field(default_factory=StickersSection)
    tasks: TasksSection = field(default_factory=TasksSection)
    daily: DailySection = field(default_factory=DailySection)
    approvals: ApprovalSection = field(default_factory=ApprovalSection)
    voice: VoiceSection = field(default_factory=VoiceSection)
    feeds: FeedsSection = field(default_factory=FeedsSection)
    memory: MemorySection = field(default_factory=MemorySection)
    story: StorySettings = field(default_factory=StorySettings)
    video: VideoSettings = field(default_factory=VideoSettings)
    bot: BotSection = field(default_factory=BotSection)
    paths: PathsSection = field(default_factory=PathsSection)


def _section(table: dict, name: str) -> dict[str, Any]:
    value = table.get(name)
    return value if isinstance(value, dict) else {}


def load_env_file(path: str = "/etc/qqbot/bot.env") -> None:
    """Load KEY=VALUE pairs without overriding variables systemd already set."""
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.readlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_config(path: str | Path) -> AppConfig:
    with open(path, "rb") as fh:
        table = tomllib.load(fh)

    onebot_raw = _section(table, "onebot")
    llm_raw = _section(table, "llm")
    dsh_raw = _section(table, "dsh")
    bot_raw = _section(table, "bot")
    paths_raw = _section(table, "paths")

    token = os.environ.get("ONEBOT_TOKEN", "").strip() or str(onebot_raw.get("token", "")).strip()

    def env_bool(name: str, default: bool) -> bool:
        value = os.environ.get(name)
        if value is None or not value.strip():
            return default
        return value.strip().lower() in ("1", "true", "yes", "on")

    image_mode = str(dsh_raw.get("image_mode", "placeholder")).strip().lower()
    if image_mode not in ("placeholder", "inline"):
        image_mode = "placeholder"
    dsh = DSHSection(
        enabled=env_bool("DSH_ENABLED", bool(dsh_raw.get("enabled", True))),
        home=os.environ.get("DSH_HOME", "").strip() or str(dsh_raw.get("home", "/var/lib/qqbot/dsh-home")),
        workspace=os.environ.get("DSH_WORKSPACE", "").strip() or str(dsh_raw.get("workspace", "/var/lib/qqbot/dsh-workspace")),
        profile=os.environ.get("DSH_PROFILE", "").strip() or str(dsh_raw.get("profile", "qqbot")),
        request_timeout=float(dsh_raw.get("request_timeout", 120.0)),
        image_mode=image_mode,
        image_dir=str(dsh_raw.get("image_dir", "images")).strip().strip("/") or "images",
        image_caption=bool(dsh_raw.get("image_caption", True)),
        caption_prompt=str(dsh_raw.get("caption_prompt") or DSHSection.caption_prompt),
        image_max_bytes=max(1024, int(dsh_raw.get("image_max_bytes", 8 * 1024 * 1024))),
        image_keep_days=max(0, int(dsh_raw.get("image_keep_days", 14))),
        image_max_files=max(0, int(dsh_raw.get("image_max_files", 1000))),
        image_caption_timeout=max(1.0, float(dsh_raw.get("image_caption_timeout", 15.0))),
        image_prepare_timeout=max(5.0, float(dsh_raw.get("image_prepare_timeout", 30.0))),
        session_rotate_idle_hours=max(0.0, float(dsh_raw.get("session_rotate_idle_hours", 24.0))),
        session_rotate_idle_hours_private=max(0.0, float(dsh_raw.get("session_rotate_idle_hours_private", 168.0))),
        session_rotate_max_hours=max(0.0, float(dsh_raw.get("session_rotate_max_hours", 0.0))),
        session_rotate_max_messages=max(0, int(dsh_raw.get("session_rotate_max_messages", 0))),
        session_rotate_daily_hour=int(dsh_raw.get("session_rotate_daily_hour", 4)),
    )

    admins_raw = os.environ.get("ADMIN_QQ_IDS", "").strip()
    if admins_raw:
        admin_qq_ids = parse_admin_ids(admins_raw)
    else:
        configured = bot_raw.get("admins", [])
        admin_qq_ids = tuple(
            int(value) for value in configured if str(value).strip().isdigit()
        ) if isinstance(configured, list) else ()

    proactive_raw = _section(bot_raw, "proactive")
    quiet_raw = proactive_raw.get("quiet_hours", [1, 7])
    quiet_hours = tuple(int(h) for h in quiet_raw) if isinstance(quiet_raw, list) else (1, 7)
    if len(quiet_hours) != 2:
        quiet_hours = (1, 7)
    proactive = ProactiveSettings(
        enabled=bool(proactive_raw.get("enabled", False)),
        groups=tuple(int(g) for g in proactive_raw.get("groups", []) if str(g).isdigit()),
        probability=min(1.0, max(0.0, float(proactive_raw.get("probability", 0.04)))),
        cooldown_seconds=int(proactive_raw.get("cooldown_seconds", 600)),
        max_per_hour=int(proactive_raw.get("max_per_hour", 4)),
        max_per_day=int(proactive_raw.get("max_per_day", 20)),
        min_context_messages=int(proactive_raw.get("min_context_messages", 2)),
        keywords=tuple(str(v) for v in proactive_raw.get("keywords", []) if str(v).strip()),
        aliases=tuple(str(v) for v in proactive_raw.get("aliases", []) if str(v).strip()),
        quiet_hours=quiet_hours,
        followup_seconds=max(0, int(proactive_raw.get("followup_seconds", 300))),
        followup_multiplier=max(1.0, float(proactive_raw.get("followup_multiplier", 2.0))),
        prompt=str(proactive_raw.get("prompt") or DEFAULT_PROMPT),
    )

    cards_raw = _section(table, "cards")
    cards = CardsSection(
        database=(
            os.environ.get("CARD_DB", "").strip()
            or str(cards_raw.get("database", "/var/lib/qqbot/characters.db"))
        ),
        bootstrap=(
            os.environ.get("CARD_BOOTSTRAP", "").strip()
            or str(
                cards_raw.get("bootstrap")
                or paths_raw.get("character", "/etc/qqbot/character.json")
            )
        ),
    )

    stickers_raw = _section(table, "stickers")
    stickers = StickersSection(
        database=(
            os.environ.get("STICKER_DB", "").strip()
            or str(stickers_raw.get("database", "/var/lib/qqbot/stickers.db"))
        ),
        directory=(
            os.environ.get("STICKER_DIR", "").strip()
            or str(stickers_raw.get("directory", "/var/lib/qqbot/stickers"))
        ),
        collect=bool(stickers_raw.get("collect", True)),
        max_per_hour=max(0, int(stickers_raw.get("max_per_hour", 20))),
        max_bytes=max(1024, int(stickers_raw.get("max_bytes", 8 * 1024 * 1024))),
        max_stored=max(0, int(stickers_raw.get("max_stored", 500))),
        phash_distance=max(0, min(64, int(stickers_raw.get("phash_distance", 4)))),
        send=bool(stickers_raw.get("send", True)),
        send_cooldown_seconds=max(0, int(stickers_raw.get("send_cooldown_seconds", 60))),
        max_sends_per_hour=max(0, int(stickers_raw.get("max_sends_per_hour", 10))),
    )

    feeds_raw = _section(table, "feeds")
    feeds = FeedsSection(
        enabled=bool(feeds_raw.get("enabled", True)),
        database=str(feeds_raw.get("database", "/var/lib/qqbot/feeds.db")),
        rsshub_base=str(feeds_raw.get("rsshub_base", "https://rsshub.liumingye.cn")),
        check_seconds=max(60, int(feeds_raw.get("check_seconds", 300))),
        max_new=max(1, int(feeds_raw.get("max_new", 5))),
        max_subs=max(0, int(feeds_raw.get("max_subs", 50))),
    )

    voice_raw = _section(table, "voice")
    voice = VoiceSection(
        enabled=bool(voice_raw.get("enabled", True)),
        provider=str(voice_raw.get("provider", "edge")).lower(),
        voice=str(voice_raw.get("voice", "zh-CN-XiaoxiaoNeural")),
        rate=str(voice_raw.get("rate", "+0%")),
        model=str(voice_raw.get("model", "stepaudio-3-tts")),
        api_key_env=str(voice_raw.get("api_key_env", "STEPFUN_API_KEY")),
        base_url=str(voice_raw.get("base_url", "https://api.stepfun.com")),
        instruction=str(voice_raw.get("instruction", "")),
        speed=float(voice_raw.get("speed", 1.0)),
        probability=max(0.0, min(1.0, float(voice_raw.get("probability", 0.25)))),
        max_chars=max(0, int(voice_raw.get("max_chars", 0))),
        cooldown_seconds=max(0, int(voice_raw.get("cooldown_seconds", 30))),
        state_file=str(voice_raw.get("state_file", "/var/lib/qqbot/voice-state.json")),
        probability_file=str(
            voice_raw.get("probability_file", "/var/lib/qqbot/voice-probability.json")
        ),
    )

    memory_raw = _section(table, "memory")
    memory = MemorySection(
        enabled=bool(memory_raw.get("enabled", True)),
        database=str(memory_raw.get("database", "")),
        archive_on_rotation=bool(memory_raw.get("archive_on_rotation", True)),
        daily_hour=min(23, max(0, int(memory_raw.get("daily_hour", 4)))),
        check_seconds=max(60, int(memory_raw.get("check_seconds", 300))),
        backfill_days=max(0, min(90, int(memory_raw.get("backfill_days", 0)))),
        retention_days=max(30, int(memory_raw.get("retention_days", 365))),
        sample_messages=max(20, min(1000, int(memory_raw.get("sample_messages", 200)))),
        max_input_chars=max(2000, min(40000, int(memory_raw.get("max_input_chars", 12000)))),
        max_output_tokens=max(256, min(4000, int(memory_raw.get("max_output_tokens", 1600)))),
        timeout=max(10.0, min(600.0, float(memory_raw.get("timeout", 120)))),
    )

    tasks_raw = _section(table, "tasks")
    tasks = TasksSection(
        database=(
            os.environ.get("TASK_DB", "").strip()
            or str(tasks_raw.get("database", "/var/lib/qqbot/tasks.db"))
        ),
        enabled=bool(tasks_raw.get("enabled", True)),
        check_seconds=max(5, int(tasks_raw.get("check_seconds", 20))),
        max_tasks=max(0, int(tasks_raw.get("max_tasks", 50))),
        max_per_chat=max(0, int(tasks_raw.get("max_per_chat", 10))),
    )

    daily_raw = _section(table, "daily")
    daily = DailySection(
        database=(
            os.environ.get("DAILY_DB", "").strip()
            or str(daily_raw.get("database", "/var/lib/qqbot/daily.db"))
        ),
        enabled=bool(daily_raw.get("enabled", True)),
        hour=min(23, max(0, int(daily_raw.get("hour", 0)))),
        minute=min(59, max(0, int(daily_raw.get("minute", 0)))),
        private=bool(daily_raw.get("private", False)),
        groups=tuple(
            int(g) for g in daily_raw.get("groups", []) if str(g).isdigit()
        ),
        min_messages=max(0, int(daily_raw.get("min_messages", 5))),
        max_late_hours=max(1.0, float(daily_raw.get("max_late_hours", 6.0))),
        check_seconds=max(30, int(daily_raw.get("check_seconds", 60))),
        sample_chars=max(200, int(daily_raw.get("sample_chars", 1600))),
        max_chars=max(40, int(daily_raw.get("max_chars", 320))),
        max_attempts=max(1, int(daily_raw.get("max_attempts", 3))),
        min_repeat=max(2, int(daily_raw.get("min_repeat", 3))),
        prompt=str(daily_raw.get("prompt") or ""),
    )

    approvals_raw = _section(table, "approvals")
    approvals = ApprovalSection(
        database=(
            os.environ.get("APPROVALS_DB", "").strip()
            or str(approvals_raw.get("database", "/var/lib/qqbot/approvals.db"))
        ),
        enabled=bool(approvals_raw.get("enabled", True)),
        check_seconds=max(1.0, float(approvals_raw.get("check_seconds", 3.0))),
    )

    usage_raw = _section(table, "usage")
    usage = UsageSection(
        database=(
            os.environ.get("USAGE_DB", "").strip()
            or str(usage_raw.get("database", "/var/lib/qqbot/usage.db"))
        ),
        retention_days=max(0, int(usage_raw.get("retention_days", 90))),
        event_retention_days=max(0, int(usage_raw.get("event_retention_days", 90))),
        daily_token_limit=max(0, int(usage_raw.get("daily_token_limit", 0))),
    )

    models_raw = _section(table, "models")
    models = ModelsSection(
        database=os.environ.get("MODEL_DB", "").strip() or str(models_raw.get("database", "/var/lib/qqbot/models.db")),
        patch=os.environ.get("MODEL_PATCH", "").strip() or str(models_raw.get("patch", "/var/lib/qqbot/dsh-state/models.patch.json")),
    )

    video_raw = _section(table, 'video')
    video = VideoSettings(
        enabled=bool(video_raw.get('enabled', True)),
        bilibili_enabled=bool(video_raw.get('bilibili_enabled', True)),
        douyin_enabled=bool(video_raw.get('douyin_enabled', False)),
        timeout=max(1.0, min(60.0, float(video_raw.get('timeout', 30)))),
        concurrency=max(1, min(4, int(video_raw.get('concurrency', 2)))),
        calls_per_turn=max(1, min(5, int(video_raw.get('calls_per_turn', 3)))),
        cache_seconds=max(0, min(600, int(video_raw.get('cache_seconds', 300)))),
        cache_entries=max(0, min(256, int(video_raw.get('cache_entries', 128)))),
        credentials_directory=str(video_raw.get('credentials_directory', '/var/lib/qqbot/video-credentials')),
        bilibili_cookies=str(video_raw.get('bilibili_cookies', '')),
        douyin_cookies=str(video_raw.get('douyin_cookies', '')),
        reaction_enabled=bool(video_raw.get('reaction_enabled', True)),
        reaction_emoji_id=video_raw.get('reaction_emoji_id', '76'),
        send_enabled=bool(video_raw.get('send_enabled', True)),
        media_directory=str(video_raw.get('media_directory', '/var/lib/qqbot/video-media')),
        delivery_database=str(video_raw.get('delivery_database', '/var/lib/qqbot/video-deliveries.db')),
        container_directory=str(video_raw.get('container_directory', '/app/qqbot-video')),
        max_send_bytes=max(1024, min(67108864, int(video_raw.get('max_send_bytes', 67108864)))),
        max_send_duration=max(1, min(600, float(video_raw.get('max_send_duration', 600)))),
        send_timeout=max(5, min(90, float(video_raw.get('send_timeout', 90)))),
        ffmpeg=str(video_raw.get('ffmpeg', '/usr/bin/ffmpeg')),
        ffprobe=str(video_raw.get('ffprobe', '/usr/bin/ffprobe')),
    )

    return AppConfig(
        onebot=OneBotSection(
            url=str(onebot_raw.get("url", "ws://127.0.0.1:3001")),
            token=token,
            self_id=int(onebot_raw.get("self_id", 0) or 0),
        ),
        llm=LLMSection(
            temperature=float(llm_raw.get("temperature", 1.0)),
            timeout=float(llm_raw.get("timeout", 60.0)),
        ),
        dsh=dsh,
        usage=usage,
        models=models,
        cards=cards,
        stickers=stickers,
        tasks=tasks,
        daily=daily,
        approvals=approvals,
        voice=voice,
        feeds=feeds,
        memory=memory,
        story=StorySettings.model_validate(_section(table, "story")),
        video=video,
        bot=BotSection(
            reply_private=bool(bot_raw.get("reply_private", True)),
            reply_group_at=bool(bot_raw.get("reply_group_at", False)),
            history_turns=int(bot_raw.get("history_turns", 24)),
            max_history_chars=int(bot_raw.get("max_history_chars", 12000)),
            max_reply_chars=int(bot_raw.get("max_reply_chars", 1200)),
            max_input_chars=int(bot_raw.get("max_input_chars", 4000)),
            lore_max_chars=int(bot_raw.get("lore_max_chars", 4000)),
            greeting_on_first_chat=bool(bot_raw.get("greeting_on_first_chat", False)),
            notify_errors=bool(bot_raw.get("notify_errors", True)),
            error_message=str(bot_raw.get("error_message", "（我这边网络或模型出了点问题，等一下再试）")),
            group_context_messages=int(bot_raw.get("group_context_messages", 30)),
            group_context_chars=int(bot_raw.get("group_context_chars", 3000)),
            group_context_images=max(
                0, min(4, int(bot_raw.get("group_context_images", 2)))
            ),
            quoted_message_context=bool(bot_raw.get("quoted_message_context", True)),
            coalesce_seconds=max(
                0.0, min(5.0, float(bot_raw.get("coalesce_seconds", 0.4)))
            ),
            coalesce_max_messages=max(
                1, min(30, int(bot_raw.get("coalesce_max_messages", 10)))
            ),
            coalesce_max_chars=max(
                1000, min(40000, int(bot_raw.get("coalesce_max_chars", 12000)))
            ),
            background_queue_timeout=max(
                0.1, min(30.0, float(bot_raw.get("background_queue_timeout", 3.0)))
            ),
            admin_qq_ids=admin_qq_ids,
            proactive=proactive,
        ),
        paths=PathsSection(
            character=str(paths_raw.get("character", "/etc/qqbot/character.json")),
            database=str(paths_raw.get("database", "/var/lib/qqbot/memory.db")),
            profile_db=(
                os.environ.get("USER_PROFILE_DB", "").strip()
                or str(paths_raw.get("profile_db", "/var/lib/qqbot/dsh-state/profile.db"))
            ),
        ),
    )


def warn_legacy_model_env() -> None:
    stale = [name for name in LEGACY_MODEL_ENV if os.environ.get(name, "").strip()]
    if stale:
        log.warning(
            "ignoring %s: model selection and parameters come from the model registry "
            "(use --use-model / --set-model)", ", ".join(stale),
        )


def load_active_model(config: AppConfig, write_patch: bool = True) -> ModelRecord:
    """Return the active registry row and, for DSH, render the route patch."""
    registry = ModelRegistry(config.models.database)
    try:
        record = registry.active()
        if record is None:
            raise ValueError(
                f"no active model in {config.models.database}; run --use-model provider/model_id"
            )
        if write_patch:
            registry.write_dsh_patch(config.models.patch)
    finally:
        registry.close()
    return record


def model_api_key(record: ModelRecord) -> str:
    """The provider key saved in the registry, else its environment fallback."""
    return (record.api_key or "").strip() or os.environ.get(record.api_key_env, "").strip()


def model_signature(config: AppConfig) -> tuple | None:
    """Current active route; cheap enough to read once per turn."""
    registry = ModelRegistry(config.models.database)
    try:
        return registry.active_signature()
    finally:
        registry.close()


def make_dsh_client(config: AppConfig, record: ModelRecord, system_prompt: str = "") -> DSHClient:
    log.info(
        "model %s: context=%d max_output=%s effort=%s",
        record.key, record.context_window,
        record.max_output_tokens or "default",
        record.effective_effort or "(model default)",
    )
    return DSHClient(
        DSHConfig(
            home=config.dsh.home,
            workspace=config.dsh.workspace,
            profile=config.dsh.profile,
            provider=record.provider,
            model=record.model_id,
            max_tokens=record.max_output_tokens or None,
            reasoning_effort=dsh_effort(record.effective_effort),
            request_timeout=config.dsh.request_timeout,
            patches=(config.models.patch,),
        ),
        system_prompt=system_prompt,
    )


def make_llm_client(config: AppConfig, record: ModelRecord) -> LLMClient:
    return LLMClient(LLMConfig(
        api_key=model_api_key(record),
        base_url=record.base_url,
        model=record.model_id,
        provider=record.provider,
        max_tokens=record.max_output_tokens or None,
        temperature=config.llm.temperature,
        timeout=config.llm.timeout,
        reasoning_effort=record.effective_effort,
    ))


def build_dsh_system_prompt() -> str:
    return (
        SAFE_PROMPT + "\n\n" + PLAIN_TEXT_PROMPT
        + "\n\n[会话隔离]\n角色与世界设定由当前会话专属段提供，不使用其他会话或旧角色作为当前身份。"
        + "\n\n[上下文说明]\n每一轮消息开头会给出当前时间、会话和发言者；时间和说话人以那一行为准。"
        + "\n\n[联网与赛程]\n有时效性的问题（赛事赛程、新闻、版本改动等）先用 web_search；需要网页正文再用 web_fetch。回答赛程/日程时不要写散文，改为只输出一个 ```schedule 代码块，内容是 JSON："
          '{"event":"赛事名","matches":[{"stage":"瑞士轮","start_time":"2026-10-24T01:00:00+08:00","team_a":"GEN","team_b":"IG","best_of":1}]}'
          "。start_time 用 ISO 8601 带时区（北京时间用 +08:00），best_of 可省略；不要附来源链接，代码块外最多一句话。其他话题不受此限制。"
    )


def _shrink_image(data: bytes, mime: str) -> tuple[bytes, str]:
    """Downscale large chat images before they go to the model.

    Every image also stays in the DSH session history, so sending 1-8 MB
    originals makes later requests proportionally slower. Re-encoding to WebP
    at 1024px cuts that by an order of magnitude with no useful detail loss.
    """
    if len(data) <= 250 * 1024:
        return data, mime
    try:
        from io import BytesIO

        from PIL import Image, ImageOps

        with Image.open(BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image)
            if max(image.size) > 1024:
                image.thumbnail((1024, 1024))
            if image.mode not in ("RGB", "RGBA"):
                image = image.convert("RGB")
            output = BytesIO()
            image.save(output, format="WEBP", quality=80)
            return output.getvalue(), "image/webp"
    except Exception as exc:  # noqa: BLE001 - keep the original on any failure
        log.warning("image shrink failed: %s", exc)
        return data, mime


