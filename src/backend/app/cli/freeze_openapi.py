"""
OpenAPI Schema Freeze CLI
=========================
Generates a versioned OpenAPI 3.1 JSON spec from the running FastAPI app.
Stores in src/docs/openapi/ for version control and CI/CD drift detection.

Usage:
    python app/cli/freeze_openapi.py
    # Produces src/docs/openapi/scaffold-v1.0.0.json

    python app/cli/freeze_openapi.py 1.1.0
    # Produces src/docs/openapi/scaffold-v1.1.0.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Add the backend directory to sys.path so that `from main import ...` works
# when running from any working directory.
# Layout:
#   D:\Linux_Work\SCAFFOLD\src\backend\app\cli\freeze_openapi.py
#   parent(1) = app/cli/
#   parent(2) = app/
#   parent(3) = backend/    ← add this to sys.path
_CLI_DIR = Path(__file__).resolve().parent          # .../src/backend/app/cli/
_BACKEND_DIR = _CLI_DIR.parent.parent               # .../src/backend/
sys.path.insert(0, str(_BACKEND_DIR))

from main import create_application  # noqa: E402


def freeze_openapi(version: str = "1.0.0") -> dict:
    """Generate the OpenAPI schema from the FastAPI app.

    The lifespan context manager is **not** triggered by ``app.openapi()``,
    so no database connection is required at freeze time.

    Returns:
        The complete OpenAPI 3.1 schema dictionary with version metadata.
    """
    app = create_application()
    schema = app.openapi()
    schema["info"]["version"] = version
    schema["info"]["title"] = "SCAFFOLD API"
    schema["info"]["description"] = (
        "SCAFFOLD BIM-native Thai residential platform (\u22643 floors)"
    )
    return schema


def _resolve_project_root() -> Path:
    r"""Walk up from the CLI script to locate the SCAFFOLD project root.

    File tree:
        src/backend/app/cli/freeze_openapi.py
        \___/\______/\___/\___/
         4     3     2     1        ← .parent calls from the script

    So: parent(4) = SCAFFOLD/
    """
    return _BACKEND_DIR.parent.parent  # .../SCAFFOLD/


def main() -> None:
    version: str = sys.argv[1] if len(sys.argv) > 1 else "1.0.0"

    project_root = _resolve_project_root()
    output_dir = project_root / "src" / "docs" / "openapi"
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"scaffold-v{version}.json"

    schema = freeze_openapi(version)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(schema, f, indent=2, ensure_ascii=False)

    paths_count = len(schema.get("paths", {}))
    schemas_count = len(
        schema.get("components", {}).get("schemas", {})
    )

    print(f"[OK] OpenAPI spec frozen: {output_path}")
    print(f"     Version: {version}")
    print(f"     Endpoints: {paths_count}")
    print(f"     Schemas: {schemas_count}")


if __name__ == "__main__":
    main()
