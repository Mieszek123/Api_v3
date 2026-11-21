"""Export Strawberry GraphQL SDL to graphql/schema.graphql or stdout."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("SECRET", "export")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://app:app@localhost:5432/api"
)

from app.gql.schema import schema  # noqa: E402

OUT = Path("graphql/schema.graphql")


def main() -> None:
    sdl = schema.as_str().rstrip() + "\n"
    if os.environ.get("EXPORT_GRAPHQL_STDOUT") == "1" or "--stdout" in sys.argv:
        sys.stdout.write(sdl)
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(sdl, encoding="utf-8")
    print(f"Wrote {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
