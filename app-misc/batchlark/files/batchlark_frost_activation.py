"""One-shot, process-local Qt/Kvantum activation used by frost builds."""

from __future__ import annotations

import os


_active_process_theme: str | None = None


def process_local_kvantum_theme() -> str | None:
    """Return the theme requested by BatchLark's own startup helper."""
    return _active_process_theme


def prepare_process_local_frost() -> tuple[bool, str | None] | None:
    global _active_process_theme
    requested_theme = os.environ.pop("FROST_KVANTUM_THEME", "")
    if requested_theme.casefold() == "system":
        _active_process_theme = None
        return None
    _active_process_theme = requested_theme or "Frost"
    previous_style = os.environ.get("QT_STYLE_OVERRIDE")
    os.environ["QT_STYLE_OVERRIDE"] = "kvantum"
    if requested_theme:
        os.environ["KVANTUM_THEME_OVERRIDE"] = requested_theme
    else:
        os.environ["KVANTUM_THEME_DEFAULT"] = "Frost"
    return (True, previous_style)


def finish_process_local_frost(state: tuple[bool, str | None] | None) -> None:
    if state is None:
        return
    _, previous_style = state
    os.environ.pop("FROST_KVANTUM_THEME", None)
    os.environ.pop("KVANTUM_THEME_OVERRIDE", None)
    os.environ.pop("KVANTUM_THEME_DEFAULT", None)
    if previous_style is None:
        os.environ.pop("QT_STYLE_OVERRIDE", None)
    else:
        os.environ["QT_STYLE_OVERRIDE"] = previous_style
