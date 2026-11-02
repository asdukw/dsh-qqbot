"""QQ admin panel entry point; implementation lives in :mod:`panel.server`."""

from __future__ import annotations

from panel.server import (
    COOKIE,
    FAIL_LIMIT,
    FAIL_WINDOW,
    AdminHandler,
    ProviderModelsError,
    _model_list,
    _provider_models_url,
    conversations_data,
    db_paths,
    db_rows,
    fmt_ts,
    ip_allowed,
    issue_session,
    main,
    page,
    scalar,
    sticker_directory,
    sticker_target,
    valid_session,
)

__all__ = [
    "COOKIE",
    "FAIL_LIMIT",
    "FAIL_WINDOW",
    "AdminHandler",
    "ProviderModelsError",
    "_model_list",
    "_provider_models_url",
    "conversations_data",
    "db_paths",
    "db_rows",
    "fmt_ts",
    "ip_allowed",
    "issue_session",
    "main",
    "page",
    "scalar",
    "sticker_directory",
    "sticker_target",
    "valid_session",
]

if __name__ == "__main__":
    raise SystemExit(main())
