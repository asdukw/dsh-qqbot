"""Command-line entry point: argument parsing, subcommands and checks."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sqlite3
import sys
import time
import tomllib

from app import run_ws
from cards.cards import CardError, CardRecord, CardRegistry
from cards.fetch import CardFetchError, fetch_card_bytes_sync
from cards.personas import PersonaStore
from config import (
    AppConfig,
    build_dsh_system_prompt,
    load_active_model,
    load_config,
    load_env_file,
    make_dsh_client,
    make_llm_client,
    model_api_key,
    warn_legacy_model_env,
)
from conversations import ConversationStore
from dsh_client import DSHError
from llm import LLMError
from models import EDITABLE, ModelRegistry, parse_key
from onebot import MessageEvent, OneBotError, OneBotWSClient


async def check_llm(config: AppConfig) -> int:
    try:
        record = load_active_model(config, write_patch=False)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not model_api_key(record):
        print(
            f"error: no API key for {record.key}; set it in the admin UI "
            f"or put {record.api_key_env} in bot.env",
            file=sys.stderr,
        )
        return 2
    client = make_llm_client(config, record)
    try:
        reply = await client.chat([
            {"role": "system", "content": "你是一个测试助手。"},
            {"role": "user", "content": "用一句话确认你能正常工作。"},
        ])
        print(f"model: {record.key}")
        print(f"reply: {reply}")
        return 0
    except LLMError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        await client.close()


async def check_dsh(config: AppConfig) -> int:
    try:
        record = load_active_model(config)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not model_api_key(record):
        print(
            f"error: no API key for {record.key}; set it in the admin UI "
            f"or put {record.api_key_env} in bot.env",
            file=sys.stderr,
        )
        return 2
    client = make_dsh_client(config, record, system_prompt=build_dsh_system_prompt())
    conversations = ConversationStore(config.paths.profile_db)
    try:
        session_id = f"selftest-{time.time_ns()}"
        conversations.record(session_id, 'private', '0', None, 'selftest')
        conversations.prepare_persona(session_id, 'private:0', 'selftest', '你是一个测试助手。')
        reply = await asyncio.to_thread(client.run, session_id, "用一句话确认你能正常工作。")
        print(f"model: {record.key} (effort={record.effective_effort or 'default'})")
        print(f"reply: {reply}")
        return 0
    except DSHError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()
        conversations.close()


async def check_onebot(config: AppConfig) -> int:
    onebot = OneBotWSClient(config.onebot, _ignore_message)
    task = asyncio.create_task(onebot.run())
    try:
        await onebot.wait_connected(15)
        await asyncio.sleep(1.5)  # let NapCat finish its lifecycle event
        info = await onebot.get_login_info()
        print(f"connected: {info}")
        return 0
    except (TimeoutError, OneBotError) as exc:
        print(f"error: could not reach NapCat OneBot WebSocket: {exc}", file=sys.stderr)
        return 1
    finally:
        await onebot.close()
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass


async def _ignore_message(_event: MessageEvent) -> None:
    return None


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logging.getLogger("websockets").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


def print_models(registry: ModelRegistry) -> None:
    for record in registry.list():
        marker = "*" if record.is_active else " "
        state = "on " if record.enabled else "off"
        effort = record.effective_effort or "-"
        print(
            f"{marker} {state} {record.key:<40} ctx={record.context_window:>9,} "
            f"max_out={record.max_output_tokens:>6,} effort={effort:<6} {record.display_name}"
        )


def print_cards(records: list[CardRecord]) -> None:
    if not records:
        print("(no character cards installed)")
        return
    for record in records:
        marker = "*" if record.is_active else " "
        tags = f" [{', '.join(record.tags)}]" if record.tags else ""
        aliases = f"  aliases={', '.join(record.aliases)}" if record.aliases else ""
        print(
            f"{marker} #{record.id:<4} {record.display_name}{tags}"
            f"  source={record.source_kind}{aliases}"
        )


def manage_cards(config: AppConfig, args: argparse.Namespace) -> int:
    registry = CardRegistry(config.cards.database)
    personas = PersonaStore(config.cards.database, registry)
    try:
        registry.bootstrap(config.cards.bootstrap)
        if getattr(args, 'switch_status', None):
            print(json.dumps(personas.job(args.switch_status), ensure_ascii=False, indent=2))
            return 0
        if getattr(args, 'resume_switch', None):
            personas.resume(args.resume_switch, delivered=args.opening_delivered)
            print(f"reconciled: {args.resume_switch}")
            return 0
        if args.use_card and not getattr(args, 'conversation', None):
            raise ValueError('--use-card requires --conversation group:<id> or private:<id>')
        if args.install_card:
            source = args.install_card
            if source.startswith(("http://", "https://", "data:")):
                data = fetch_card_bytes_sync(source)
                record, created = registry.install_bytes(
                    data, source=source, source_kind="url", installed_by="cli",
                )
            else:
                record, created = registry.install_path(source, installed_by="cli")
            state = "installed" if created else "already installed"
            print(f"{state}: #{record.id} {record.display_name}")
            registry.ensure_active()
        if args.use_card:
            record = registry.resolve(args.use_card)
            if record is None:
                raise ValueError(f"no such character card: {args.use_card}")
            for conversation_id in dict.fromkeys(args.conversation):
                job = personas.enqueue(conversation_id, record, actor='cli')
                print(f"switch: {job['id']} {conversation_id} {job['phase']}")
        if args.add_card_alias or args.remove_card_alias:
            active = registry.active()
            if active is None:
                raise ValueError("no active character card; run --use-card first")
            if args.add_card_alias:
                active = registry.add_alias(active.id, args.add_card_alias)
            if args.remove_card_alias:
                active = registry.remove_alias(active.id, args.remove_card_alias)
            print(f"aliases for #{active.id} {active.display_name}: {', '.join(active.aliases) or '-'}")
        print_cards(registry.search(args.search_cards) if args.search_cards else registry.list())
        if (
            args.install_card
            or args.use_card
            or args.add_card_alias
            or args.remove_card_alias
        ):
            print("the running bot executes queued switches when OneBot is connected")
        return 0
    except (CardError, CardFetchError, OSError, sqlite3.Error, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        personas.close()
        registry.close()


def manage_models(config: AppConfig, args: argparse.Namespace) -> int:
    registry = ModelRegistry(config.models.database)
    try:
        if args.set_model:
            provider, model_id = parse_key(args.set_model[0])
            fields: dict[str, str] = {}
            for item in args.set_model[1:]:
                name, sep, value = item.partition("=")
                if not sep:
                    raise ValueError(f"expected FIELD=VALUE, got {item!r}")
                fields[name.strip()] = value
            registry.upsert(provider, model_id, fields)
        if args.use_model:
            registry.use(*parse_key(args.use_model))
        print_models(registry)
        if args.set_model or args.use_model:
            print("the running bot picks this up on its next message")
        return 0
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        registry.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="QQ chat bot (NapCat + LLM)")
    parser.add_argument("--config", default="/etc/qqbot/config.toml")
    parser.add_argument("--check", action="store_true", help="test the configured model API and exit")
    parser.add_argument("--check-dsh", action="store_true", help="test the DSH runtime and exit")
    parser.add_argument("--check-onebot", action="store_true", help="test the NapCat connection and exit")
    parser.add_argument("--show-card", action="store_true", help="print the parsed character card and exit")
    parser.add_argument("--list-models", action="store_true", help="print the model registry and exit")
    parser.add_argument("--use-model", metavar="PROVIDER/MODEL", help="make a registered model active and exit")
    parser.add_argument(
        "--set-model", nargs="+", metavar=("PROVIDER/MODEL", "FIELD=VALUE"),
        help=f"create or update a model row and exit; fields: {', '.join(EDITABLE)}",
    )
    parser.add_argument("--list-cards", action="store_true", help="print the character card library and exit")
    parser.add_argument("--use-card", metavar="ID|NAME", help="queue a conversation-scoped card switch")
    parser.add_argument("--conversation", action="append", help="explicit group:<id> or private:<id>; repeat for fanout")
    parser.add_argument("--switch-status", metavar="JOB", help="print durable switch status and receipts")
    parser.add_argument("--resume-switch", metavar="JOB", help="explicitly retry an interrupted switch")
    parser.add_argument("--opening-delivered", action="store_true", help="confirm opening already delivered; do not resend")
    parser.add_argument("--install-card", metavar="URL|PATH", help="install a character card and exit")
    parser.add_argument("--search-cards", metavar="QUERY", help="search the character card library and exit")
    parser.add_argument(
        "--add-card-alias", metavar="NAME",
        help="add an address alias to the active character card and exit",
    )
    parser.add_argument(
        "--remove-card-alias", metavar="NAME",
        help="remove an address alias from the active character card and exit",
    )
    args = parser.parse_args()

    setup_logging()
    load_env_file()
    try:
        config = load_config(args.config)
    except (OSError, tomllib.TOMLDecodeError, ValueError) as exc:
        print(f"error: cannot load config {args.config}: {exc}", file=sys.stderr)
        return 2
    warn_legacy_model_env()
    os.environ["QQBOT_MEMORY_ENABLED"] = "1" if config.memory.enabled else "0"

    if args.show_card:
        registry = CardRegistry(config.cards.database)
        try:
            record = registry.bootstrap(config.cards.bootstrap)
            if record is None:
                print("error: no character card installed", file=sys.stderr)
                return 1
            card = record.card
            print(f"id: #{record.id}")
            print(f"name: {card.name}")
            print(f"source: {record.source_kind} {record.source or '-'}")
            print(f"imported as: {card.payload.get('_import', {})}")
            print(f"description chars: {len(card.data['description'])}")
            print(f"lorebook entries: {len(card.lorebook.entries)}")
            return 0
        except (CardError, OSError, sqlite3.Error) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        finally:
            registry.close()

    if args.list_models or args.use_model or args.set_model:
        return manage_models(config, args)

    if (
        args.list_cards
        or args.switch_status
        or args.resume_switch
        or args.use_card
        or args.install_card
        or args.search_cards
        or args.add_card_alias
        or args.remove_card_alias
    ):
        return manage_cards(config, args)

    if args.check_dsh or (args.check and config.dsh.enabled):
        return asyncio.run(check_dsh(config))
    if args.check:
        return asyncio.run(check_llm(config))
    if args.check_onebot:
        return asyncio.run(check_onebot(config))
    return asyncio.run(run_ws(config))


if __name__ == "__main__":
    raise SystemExit(main())
