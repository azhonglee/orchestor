from __future__ import annotations

import json
from typing import Any


def render_output(payload: dict[str, Any], *, raw: bool, text_value: str | None = None) -> tuple[str | None, str | None]:
    if raw:
        return None, text_value if text_value is not None else ""

    return json.dumps(payload, indent=2, ensure_ascii=False), None
