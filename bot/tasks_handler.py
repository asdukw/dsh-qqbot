"""Scheduled task handling, split out of Bot."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from config import TZ, AppConfig
from dsh_client import DSHError
from llm import LLMError
from log_context import get_logger
from onebot import MessageEvent
from prompt import build_system_prompt
from tasks import (
    TZ as TASK_TZ,
)
from tasks import (
    TaskScheduler,
    TaskStore,
    describe_record,
    describe_target,
    next_run_for,
    parse_task,
    render_task_list,
    resolve_target,
    spec_of,
)

log = get_logger("qqbot")


class TaskHandler:
    """Owns the task scheduler plus admin task CRUD and generation."""

    def __init__(
        self,
        config: AppConfig,
        store: TaskStore | None,
        client: Any,
        dsh: Any,
        persona_of: Any,
        prepare_persona: Any,
        is_admin: Any,
        send_to_chat: Any,
        slot: Any,
        ready: Any = None,
    ) -> None:
        self.config = config
        self.store = store
        self.client = client
        self.dsh = dsh
        self.persona_of = persona_of
        self.prepare_persona = prepare_persona
        self.is_admin = is_admin
        self.send_to_chat = send_to_chat
        self.slot = slot
        self._ready = ready
        self.scheduler: TaskScheduler | None = None

    @staticmethod
    def _append_note(reply: str, note: str) -> str:
        return f"{reply}" + ("" if not reply else chr(10)) + note

    async def handle_task_management(
        self, event: MessageEvent, reply: str, action: str, argument: str
    ) -> str:
        """List/delete/pause/resume tasks in the current chat, admins only."""
        if not self.is_admin(event.user_id):
            return reply
        store = self.store
        if store is None or not self.config.tasks.enabled:
            return reply
        chat_type, chat_id = resolve_target(
            "here", event.message_type, event.user_id, event.group_id
        )
        rows = [
            row
            for row in store.list(limit=200)
            if row.chat_type == chat_type and row.chat_id == chat_id
        ]
        if action == "列表":
            return self._append_note(reply, render_task_list(rows))

        record = None
        if argument.isdigit():
            record = next((row for row in rows if row.id == int(argument)), None)
        elif argument:
            matches = [
                row for row in rows if argument in row.instruction or argument in row.message
            ]
            if len(matches) == 1:
                record = matches[0]
            elif len(matches) > 1:
                listing = chr(10).join(
                    f"#{row.id} {describe_record(row)} {row.instruction}" for row in matches[:5]
                )
                return self._append_note(reply, f"有多个匹配，请用编号：{chr(10)}{listing}")
        if record is None:
            return self._append_note(reply, f"没找到匹配的任务：{argument or '（空）'}")

        if action == "删除":
            store.delete(record.id)
            note = f"已删除任务 #{record.id}（{describe_record(record)}）"
        elif action == "暂停":
            store.set_enabled(record.id, False, None)
            note = f"已暂停任务 #{record.id}"
        else:  # 恢复
            try:
                next_run = next_run_for(spec_of(record), datetime.now(TASK_TZ))
            except ValueError as exc:
                return self._append_note(reply, f"恢复失败：{exc}")
            store.set_enabled(record.id, True, next_run)
            note = (
                f"已恢复任务 #{record.id}，下次 "
                f"{next_run.strftime('%m-%d %H:%M')}"
            )
        return self._append_note(reply, note)

    async def handle_task_request(
        self, event: MessageEvent, reply: str, description: str
    ) -> str:
        """Create a task the model asked for; non-admins are silently ignored."""
        if not self.is_admin(event.user_id):
            log.info("ignoring task request from non-admin %s", event.user_id)
            return reply
        try:
            record, next_run = await self.create_task(event, description)
        except (ValueError, LLMError) as exc:
            log.warning("task request failed: %s", exc)
            note = f"（定时任务创建失败：{exc}）"
            return f"{reply}\n{note}" if reply else note
        line = (
            f"（已创建任务 #{record.id}：{describe_record(record)}，"
            f"发送到{describe_target(record)}，"
            f"下次 {next_run.strftime('%m-%d %H:%M')}，内容：{record.message}）"
        )
        return f"{reply}\n{line}" if reply else line

    def hint(self, event: MessageEvent) -> str:
        if (
            self.store is None
            or not self.config.tasks.enabled
            or not self.is_admin(event.user_id)
        ):
            return ""
        return (
            "\n" + "（对方是管理员：想让我定时提醒/定时发消息时，在回复最后单独一行写 "
            "[定时: 原始描述]，例如 [定时: 每天早上8点提醒我起床]；"
            "查看/删除/暂停现有任务时写 [定时列表]、[定时删除: 关键词]、"
            "[定时暂停: 关键词]、[定时恢复: 关键词]。adapter 会执行并附上结果。"
            "其他情况正常聊天。）"
        )

    def start_scheduler(self) -> None:
        if self.store is None or not self.config.tasks.enabled:
            return
        self.scheduler = TaskScheduler(
            self.store,
            self.send_scheduled,
            check_seconds=self.config.tasks.check_seconds,
            ready=lambda: bool(self._ready()) if self._ready is not None else False,
        )
        self.scheduler.start()
        log.info("task scheduler started (%d task(s))", self.store.count())

    async def send_scheduled(self, task: Any) -> None:
        conversation_id = f"{task.chat_type}:{task.chat_id}"
        async with self.slot(conversation_id):
            self.persona_of(conversation_id)
            await self.send_scheduled_locked(task)

    async def send_scheduled_locked(self, task: Any) -> None:
        text = task.message
        if getattr(task, "mode", "fixed") == "generate":
            text = await self.compose_task_message(task)
        if not text.strip():
            log.warning(
                "scheduled task #%s produced no visible text", getattr(task, "id", "?")
            )
            return
        await self.send_to_chat(task.chat_type, task.chat_id, text)

    async def compose_task_message(self, task: Any) -> str:
        """Let DSH (tools included) or the card write the scheduled line."""
        conversation_id = (
            f"group:{task.chat_id}"
            if getattr(task, "chat_type", "") == "group"
            else f"private:{task.chat_id}"
        )
        prompt = (
            f"[定时任务] {task.message}。现在是 "
            f"{datetime.now(TZ).strftime('%Y-%m-%d %H:%M')}，"
            "按人设完成这件事，只输出要发送的内容。"
        )
        persona = self.persona_of(conversation_id)
        if self.dsh is not None:
            task_session = f"task-{task.id}-p{persona.epoch}-{persona.record.fingerprint[:12]}"
            self.prepare_persona(conversation_id, task_session, None, prompt)
            try:
                reply = await asyncio.to_thread(
                    self.dsh.run, task_session, prompt
                )
            except DSHError as exc:
                log.warning("task #%s DSH generation failed: %s", task.id, exc)
            else:
                if reply.strip():
                    return reply.strip()
        card = persona.card
        lore = card.lorebook.select(prompt, max_chars=self.config.bot.lore_max_chars)
        system = build_system_prompt(card.data, card.name, "群友", datetime.now(TZ), lore)
        try:
            reply = await self.client.chat([
                {
                    "role": "system",
                    "content": system
                    + "\n\n[定时任务]\n现在是任务触发时间，按人设发一句提醒，"
                      "不要解释，也不要提自己是 AI。",
                },
                {
                    "role": "user",
                    "content": f"任务：{task.message}。只输出要发送的那一句话。",
                },
            ], purpose="task_generate", conversation_id=conversation_id)
        except LLMError as exc:
            log.warning("task #%s generation failed: %s", task.id, exc)
            return task.message
        return reply.strip() or task.message

    async def create_task(
        self, event: MessageEvent, description: str
    ) -> tuple[Any, Any]:
        """Parse and store an admin task; returns (record, next_run)."""
        store = self.store
        if store is None or not self.config.tasks.enabled:
            raise ValueError("定时任务没有启用")
        if self.config.tasks.max_tasks and store.count() >= self.config.tasks.max_tasks:
            raise ValueError(f"任务数已达上限（{self.config.tasks.max_tasks}）")
        now = datetime.now(TASK_TZ)
        if event.message_type == "group" and event.group_id is not None:
            origin_conversation = f"group:{event.group_id}"
        elif event.message_type == "private":
            origin_conversation = f"private:{event.user_id}"
        else:
            origin_conversation = ""
        spec, _ = await parse_task(
            self.client, description, now, conversation_id=origin_conversation
        )
        # Parsing takes time; schedule from the moment the task is created.
        next_run = next_run_for(spec, datetime.now(TASK_TZ))
        if self.config.tasks.max_tasks and store.count() >= self.config.tasks.max_tasks:
            raise ValueError(f"任务数已达上限（{self.config.tasks.max_tasks}）")
        chat_type, chat_id = resolve_target(
            spec.target,
            event.message_type,
            event.user_id,
            event.group_id,
        )
        if (
            self.config.tasks.max_per_chat
            and store.count_for(chat_type, chat_id) >= self.config.tasks.max_per_chat
        ):
            raise ValueError(
                f"这个会话的任务数已达上限（{self.config.tasks.max_per_chat}）"
            )
        record = store.add(
            chat_type=chat_type,
            chat_id=int(chat_id),
            created_by=str(event.user_id),
            instruction=description,
            spec=spec,
            next_run=next_run,
        )
        return record, next_run

    def resume_task(self, record: Any) -> Any:
        store = self.store
        assert store is not None
        return store.set_enabled(record.id, True, next_run_for(spec_of(record), datetime.now(TASK_TZ)))
