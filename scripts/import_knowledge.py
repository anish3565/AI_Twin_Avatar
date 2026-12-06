"""One-time import of knowledge/*.md into the knowledge_sections table.

Run from the project root after migration 002 has been applied:
    python scripts/import_knowledge.py

Does nothing if the table already has rows, so it is safe to run twice.
"""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
TITLES = {"resume": "Resume", "faq": "FAQ", "projects": "Projects", "education": "Education"}


def main() -> None:
    load_dotenv(ROOT / ".env")
    files = sorted((ROOT / "knowledge").glob("*.md"))
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10) as conn:
        existing = conn.execute("select count(*) from knowledge_sections").fetchone()[0]
        if existing:
            print(f"knowledge_sections already has {existing} rows; nothing imported.")
            return
        for position, path in enumerate(files):
            body = path.read_text(encoding="utf-8").strip()
            if not body:
                continue
            title = TITLES.get(path.stem, path.stem.title())
            conn.execute(
                "insert into knowledge_sections (title, body, position) values (%s, %s, %s)",
                (title, body, position),
            )
            print(f"imported {title} from {path.name}")
    print("done")


if __name__ == "__main__":
    main()
