"""SQLite-to-PostgreSQL backup, schema migration, data copy, validation, and rollback tool."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import MetaData, func, select, text

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.database import Base, build_engine, normalize_database_url  # noqa: E402
import backend.models  # noqa: F401  # Register all ORM tables


def backup_sqlite_db(sqlite_path: Path, backup_dir: Path) -> Path:
    """Create a timestamped backup copy of the source SQLite database."""
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {sqlite_path}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = backup_dir / f"{sqlite_path.stem}_{ts}{sqlite_path.suffix}"
    shutil.copy2(sqlite_path, dest)
    return dest


def run_alembic_upgrade(target_url: str) -> None:
    cfg = AlembicConfig(str(ROOT_DIR / "alembic.ini"))
    norm = normalize_database_url(target_url)
    cfg.set_main_option("sqlalchemy.url", norm)
    cfg.attributes["database_url"] = norm
    command.upgrade(cfg, "head")


def validate_migration(sqlite_url: str, target_url: str) -> dict[str, Any]:
    """Compare row counts across all ORM tables between source SQLite and target database."""
    src_engine = build_engine(sqlite_url)
    dst_engine = build_engine(target_url)
    report: dict[str, Any] = {"tables": {}, "mismatches": [], "all_matched": True}
    try:
        with src_engine.connect() as src_conn, dst_engine.connect() as dst_conn:
            for table in Base.metadata.sorted_tables:
                src_cnt = int(src_conn.execute(select(func.count()).select_from(table)).scalar_one())
                dst_cnt = int(dst_conn.execute(select(func.count()).select_from(table)).scalar_one())
                report["tables"][table.name] = {"source": src_cnt, "target": dst_cnt}
                if src_cnt != dst_cnt:
                    report["mismatches"].append({"table": table.name, "source": src_cnt, "target": dst_cnt})
                    report["all_matched"] = False
    finally:
        src_engine.dispose()
        dst_engine.dispose()
    return report


def migrate_data(
    sqlite_path: Path,
    target_url: str,
    *,
    backup_dir: Path,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Backup SQLite, upgrade target schema via Alembic, copy rows in FK order, reset sequences, validate."""
    sqlite_url = f"sqlite:///{sqlite_path.as_posix()}"
    backup_file = backup_sqlite_db(sqlite_path, backup_dir)
    norm_target = normalize_database_url(target_url)

    if dry_run:
        return {
            "dry_run": True,
            "backup_file": str(backup_file),
            "source_url": sqlite_url,
            "target_dialect": build_engine(norm_target).dialect.name,
            "tables_planned": [t.name for t in Base.metadata.sorted_tables],
        }

    run_alembic_upgrade(norm_target)
    src_engine = build_engine(sqlite_url)
    dst_engine = build_engine(norm_target)
    copied_counts: dict[str, int] = {}

    try:
        with src_engine.connect() as src_conn, dst_engine.begin() as dst_conn:
            # Clear target in reverse FK order to guarantee idempotent re-runs on fresh/staging DBs
            for table in reversed(Base.metadata.sorted_tables):
                dst_conn.execute(table.delete())

            for table in Base.metadata.sorted_tables:
                rows = src_conn.execute(select(table)).mappings().all()
                dict_rows = [dict(r) for r in rows]
                if dict_rows:
                    dst_conn.execute(table.insert(), dict_rows)
                copied_counts[table.name] = len(dict_rows)

                # Reset PostgreSQL serial sequences to MAX(id)
                if dst_engine.dialect.name == "postgresql" and "id" in table.c:
                    dst_conn.execute(
                        text(
                            "SELECT setval(pg_get_serial_sequence(:tbl, 'id'), "
                            "COALESCE((SELECT MAX(id) FROM " + table.name + "), 1), "
                            "(SELECT COUNT(*) > 0 FROM " + table.name + "))"
                        ),
                        {"tbl": table.name},
                    )
    finally:
        src_engine.dispose()
        dst_engine.dispose()

    validation = validate_migration(sqlite_url, norm_target)
    return {
        "dry_run": False,
        "backup_file": str(backup_file),
        "copied_counts": copied_counts,
        "validation": validation,
    }


def rollback_target(target_url: str) -> dict[str, Any]:
    """Safely truncate all migrated rows from target database in reverse FK order."""
    dst_engine = build_engine(normalize_database_url(target_url))
    cleared: list[str] = []
    try:
        with dst_engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                conn.execute(table.delete())
                cleared.append(table.name)
    finally:
        dst_engine.dispose()
    return {"rolled_back_tables": cleared}


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate Shunya SQLite database to PostgreSQL.")
    parser.add_argument("--sqlite-path", type=Path, required=True)
    parser.add_argument("--target-url", required=True, help="Target PostgreSQL or SQLite SQLAlchemy URL.")
    parser.add_argument("--backup-dir", type=Path, default=ROOT_DIR / "data" / "backups")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--rollback", action="store_true")
    args = parser.parse_args()

    if args.rollback:
        out = rollback_target(args.target_url)
    elif args.validate_only:
        out = validate_migration(f"sqlite:///{args.sqlite_path.as_posix()}", args.target_url)
    else:
        out = migrate_data(
            args.sqlite_path,
            args.target_url,
            backup_dir=args.backup_dir,
            dry_run=args.dry_run,
        )
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
