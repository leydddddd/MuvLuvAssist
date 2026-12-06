"""Offline BestHTTP MasterDataPackage (Lz4BlockArray + MessagePack) loader."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import lz4.block
import msgpack

from muvluv_assist.paths import default_log_dir

_SCHEMA_PATH = Path(__file__).resolve().parent / "master_schema.json"
_DEFAULT_BESTHTTP_DIR = (
    Path(os.environ.get("USERPROFILE", str(Path.home())))
    / "AppData"
    / "LocalLow"
    / "KMS"
    / "マブラヴ・ガールズガーデン"
    / "com.Tivadar.Best.HTTP.v3"
    / "LocalCache"
    / "Content"
)


@dataclass
class MasterDB:
    """In-memory indexed view of decoded BestHTTP master tables and enums."""

    tables: dict[str, list[dict[str, Any]]]
    enums: dict[str, dict[str, Any]]
    source_path: str = ""
    source_mtime: float = 0.0
    source_size: int = 0

    def by_id(self, table_name: str) -> dict[int, dict[str, Any]]:
        """Return `{Id: row}` index for `table_name`."""
        return {
            int(row["Id"]): row
            for row in self.tables.get(table_name, [])
            if "Id" in row and row["Id"] is not None
        }


def _is_valid_master_package(cache_path: Path) -> bool:
    """Return True iff `cache_path` decodes as a non-empty MasterDataPackage union array."""
    try:
        pkg = decode_lz4_block_array(cache_path)
    except Exception:
        return False
    if not isinstance(pkg, (list, tuple)) or len(pkg) == 0:
        return False
    present = pkg[0]
    if not isinstance(present, (list, tuple)) or len(present) == 0:
        return False
    return any(
        isinstance(item, (list, tuple))
        and len(item) == 2
        and isinstance(item[0], int)
        and not isinstance(item[0], bool)
        for item in present
    )


def find_latest_master_cache(base_dir: Path | None = None) -> Path | None:
    """Find the newest valid MasterDataPackage `content.cache` under BestHTTP's LocalCache/Content."""
    root = base_dir or _DEFAULT_BESTHTTP_DIR
    if not root.is_dir():
        return None
    candidates = [p for p in root.rglob("content.cache") if p.is_file()]
    if not candidates:
        return None
    large = sorted(
        [p for p in candidates if p.stat().st_size >= 200_000],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    small = sorted(
        [p for p in candidates if p.stat().st_size < 200_000],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for path in large + small:
        if _is_valid_master_package(path):
            return path
    return None


def decode_lz4_block_array(cache_path: Path) -> Any:
    """Decode a BestHTTP `Lz4BlockArray` MessagePack file."""
    data = cache_path.read_bytes()
    raw = msgpack.unpackb(data, strict_map_key=False)
    unpacker = msgpack.Unpacker(raw=False)
    unpacker.feed(raw[0].data)
    sizes = list(unpacker)
    chunks = [lz4.block.decompress(blk, uncompressed_size=sz) for blk, sz in zip(raw[1:], sizes)]
    return msgpack.unpackb(b"".join(chunks), strict_map_key=False)


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, bytes):
        return obj.hex()
    if isinstance(obj, msgpack.ExtType):
        return {"_ext_code": obj.code, "len": len(obj.data)}
    if isinstance(obj, msgpack.Timestamp):
        return obj.to_unix()
    if isinstance(obj, (list, tuple)):
        return [_json_safe(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    return obj


def _map_record(cls_name: str, rec: Any, schemas: dict[str, dict[str, str]]) -> dict[str, Any]:
    schema = schemas.get(cls_name, {})
    if isinstance(rec, (list, tuple)):
        return {schema.get(str(i), f"key_{i}"): _json_safe(rec[i]) for i in range(len(rec))}
    if isinstance(rec, dict):
        return {schema.get(str(k), str(k)): _json_safe(v) for k, v in rec.items()}
    return {"value": _json_safe(rec)}


def load_master_db(
    cache_path: Path | None = None,
    out_cache_path: Path | None = None,
    schema_path: Path | None = None,
) -> MasterDB:
    """Load MasterDB from `logs/master_cache/master_db.json`, refreshing if `content.cache` changed."""
    schema_file = schema_path or _SCHEMA_PATH
    schema_data = json.loads(schema_file.read_text(encoding="utf-8"))
    union_map: dict[int, str] = {int(k): v for k, v in schema_data["union_map"].items()}
    schemas: dict[str, dict[str, str]] = schema_data["schemas"]
    enums: dict[str, dict[str, Any]] = schema_data["enums"]

    src = cache_path or find_latest_master_cache()
    out = out_cache_path or (default_log_dir() / "master_cache" / "master_db.json")

    src_mtime = src.stat().st_mtime if src and src.is_file() else 0.0
    src_size = src.stat().st_size if src and src.is_file() else 0

    cached_db: MasterDB | None = None
    if out.is_file():
        cached = json.loads(out.read_text(encoding="utf-8"))
        meta = cached.get("_meta", {})
        cached_db = MasterDB(
            tables=cached.get("tables", {}),
            enums=enums,
            source_path=str(meta.get("source_path", "")),
            source_mtime=float(meta.get("source_mtime", 0.0)),
            source_size=int(meta.get("source_size", 0)),
        )
        if (
            src is None
            or (
                meta.get("source_path") == str(src)
                and meta.get("source_mtime") == src_mtime
                and meta.get("source_size") == src_size
            )
        ):
            return cached_db

    if src is None or not src.is_file():
        raise FileNotFoundError(
            f"BestHTTP content.cache not found under {_DEFAULT_BESTHTTP_DIR} "
            f"and no cached master_db.json exists at {out}."
        )

    try:
        pkg = decode_lz4_block_array(src)
    except Exception:
        if cached_db is not None:
            return cached_db
        raise
    present = pkg[0] if isinstance(pkg, (list, tuple)) and len(pkg) > 0 else []
    tables: dict[str, list[dict[str, Any]]] = {t: [] for t in schemas}

    for item in present:
        if isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[0], int):
            cls_name = union_map.get(item[0])
            if cls_name and cls_name in tables:
                tables[cls_name].append(_map_record(cls_name, item[1], schemas))

    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "_meta": {
            "source_path": str(src),
            "source_mtime": src_mtime,
            "source_size": src_size,
        },
        "tables": tables,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return MasterDB(
        tables=tables,
        enums=enums,
        source_path=str(src),
        source_mtime=src_mtime,
        source_size=src_size,
    )
