"""Write openapi.json, from which the web app's hooks are generated.

Run from apps/api after changing an endpoint or a schema:

    uv run python scripts/export_openapi.py
"""

import json
import os
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "truck_routing.platform.settings")

import django

django.setup(set_prefix=False)

from truck_routing.api import api  # noqa: E402 - Django must be set up first

OUTPUT = Path(__file__).parent.parent / "openapi.json"


def render() -> str:
    return json.dumps(api.get_openapi_schema(path_prefix="/api/"), indent=2) + "\n"


if __name__ == "__main__":
    OUTPUT.write_text(render())
