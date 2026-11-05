"""Voice reply synthesis and sending, split out of Bot."""

from __future__ import annotations

import base64
import random
import time
from dataclasses import replace
from typing import Any

from config import AppConfig, VoiceSection
from content_policy import require_safe
from log_context import get_logger
from onebot import MessageEvent, OneBotError

from voice.voice import (
    VoiceError,
    synthesize,
    synthesize_fish,
    synthesize_stepfun,
)
from voice.voice_settings import ProbabilityStore, VoiceSettingsError, VoiceStore

log = get_logger("qqbot")


class VoiceHandler:
    """Owns per-chat voice cooldown state and voice sending."""

    def __init__(self, config: AppConfig, onebot: Any, remember_own_message: Any) -> None:
        self.config = config
        self.onebot = onebot
        self._remember_own_message = remember_own_message
        # Voice replies are rate limited per chat as well.
        self._last: dict[int, float] = {}

    def section(self) -> VoiceSection:
        """config.toml 的 [voice] 叠加面板选择；文件缺失或无效时退回配置。"""
        base = self.config.voice
        try:
            override = ProbabilityStore(base.probability_file).get()
        except VoiceSettingsError as exc:
            log.warning("ignoring voice probability: %s", exc)
        else:
            if override is not None:
                base = replace(base, probability=override.probability)
        try:
            selection = VoiceStore(base.state_file).active()
        except VoiceSettingsError as exc:
            log.warning("ignoring voice settings: %s", exc)
            return base
        if selection is None:
            return base
        return replace(
            base,
            provider=selection.provider,
            voice=selection.voice,
            model=selection.model,
            api_key_env=selection.api_key_env,
            base_url=selection.base_url,
        )

    async def send_voice(self, event: MessageEvent, text: str) -> bool:
        require_safe(text)
        config = self.section()
        if not config.enabled:
            log.info("voice skipped: disabled")
            return False
        text = " ".join(text.split())
        if not text:
            log.info("voice skipped: empty spoken text")
            return False
        if config.max_chars > 0 and len(text) > config.max_chars:
            log.info("voice skipped: spoken text %d > %d chars", len(text), config.max_chars)
            return False
        key = event.group_id if event.group_id is not None else event.user_id
        now = time.time()
        if now - self._last.get(key, 0.0) < config.cooldown_seconds:
            log.info("voice skipped: cooldown (%ss)", config.cooldown_seconds)
            return False
        try:
            if config.provider == "fish":
                audio = await synthesize_fish(
                    text,
                    reference_id=config.voice,
                    model=config.model,
                    api_key_env=config.api_key_env,
                    base_url=config.base_url,
                )
            elif config.provider == "stepfun":
                audio = await synthesize_stepfun(
                    text,
                    voice=config.voice,
                    model=config.model,
                    api_key_env=config.api_key_env,
                    base_url=config.base_url,
                    instruction=config.instruction,
                    speed=config.speed,
                )
            else:
                audio = await synthesize(text, voice=config.voice, rate=config.rate)
        except VoiceError as exc:
            log.warning("voice synthesis failed: %s", exc)
            return False
        file = "base64://" + base64.b64encode(audio).decode("ascii")
        try:
            if event.message_type == "group" and event.group_id is not None:
                sent = await self.onebot.send_group_record(event.group_id, file)
                self._remember_own_message(
                    event.group_id, int(sent.get("message_id") or 0)
                )
            else:
                await self.onebot.send_private_record(event.user_id, file)
        except (OneBotError, TypeError, ValueError) as exc:
            log.error("failed to send voice: %s", exc)
            return False
        self._last[key] = now
        log.info("voice reply sent to %s (%d bytes)", key, len(audio))
        return True

    def roll(self, text: str) -> bool:
        """Random gate for voicing an unmarked proactive reply."""
        config = self.section()
        if not config.enabled or config.probability <= 0:
            return False
        cleaned = " ".join((text or "").split())
        if not cleaned:
            return False
        return random.random() < config.probability

    def hint(self) -> str:
        if not self.config.voice.enabled:
            return ""
        limit = (
            f"控制在 {self.config.voice.max_chars} 字以内"
            if self.config.voice.max_chars > 0
            else "不要长篇大论（上限 1000 字）"
        )
        return (
            chr(10) + "（对方明确要求发语音/听语音/用语音说时，你必须使用 [语音]："
            "在回复最后单独一行写 [语音]，把要说的正文" + limit +
            "；括号里的动作描写不会被读出来。其他时候想用语音也可以用。）"
        )
