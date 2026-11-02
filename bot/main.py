"""QQ chat bot entry point; implementation lives in :mod:`app` and :mod:`cli.entry`."""

from __future__ import annotations

from app import Bot, build_bot, run_ws
from cli.entry import check_dsh, check_llm, check_onebot, main
from config import (
    TZ,
    AppConfig,
    _shrink_image,
    build_dsh_system_prompt,
    load_active_model,
    load_config,
    load_env_file,
    make_dsh_client,
    make_llm_client,
    model_api_key,
    model_signature,
    warn_legacy_model_env,
)

__all__ = [
    "TZ",
    "AppConfig",
    "Bot",
    "_shrink_image",
    "build_bot",
    "build_dsh_system_prompt",
    "check_dsh",
    "check_llm",
    "check_onebot",
    "load_active_model",
    "load_config",
    "load_env_file",
    "main",
    "make_dsh_client",
    "make_llm_client",
    "model_api_key",
    "model_signature",
    "run_ws",
    "warn_legacy_model_env",
]

if __name__ == "__main__":
    raise SystemExit(main())
