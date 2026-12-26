"""Write cowork/openapi.json from the routes. Run from backend/ after changing the Cowork API:

    .venv/bin/python scripts/export_openapi.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, cowork  # noqa: E402
from app.main import app  # noqa: E402

if __name__ == "__main__":
    path = config.COWORK_DIR / "openapi.json"
    path.write_text(json.dumps(cowork.openapi(app), indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {path}")
