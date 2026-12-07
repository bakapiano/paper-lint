"""Local Web Portal package for paper-lint."""

from __future__ import annotations

__all__ = ["create_app", "app"]


def __getattr__(name: str):
    if name in ("create_app", "app"):
        from paper_lint.web.app import app, create_app

        return create_app if name == "create_app" else app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
