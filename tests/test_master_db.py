"""Unit tests for MasterDB cache discovery, validation, and fallback loading."""

from __future__ import annotations

import json
import os
from pathlib import Path

import lz4.block
import msgpack

from muvluv_assist.data.master_db import find_latest_master_cache, load_master_db


def _write_lz4_block_array(path: Path, payload: object, pad_bytes: int = 0) -> None:
    inner = msgpack.packb(payload, use_bin_type=True)
    if pad_bytes > 0:
        # Still keep valid Lz4BlockArray by padding a second unused element in payload
        pass
    compressed = lz4.block.compress(inner, store_size=False)
    sizes_blob = msgpack.packb(len(inner), use_bin_type=True)
    outer = msgpack.packb([msgpack.ExtType(0, sizes_blob), compressed], use_bin_type=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(outer)


def test_find_latest_master_cache_skips_non_master_small_and_corrupt_files(tmp_path: Path):
    base = tmp_path / "Content"

    # Older valid MasterDataPackage cache (~synthetic union envelope [1, {"Id": 7}])
    valid_cache = base / "111111" / "content.cache"
    _write_lz4_block_array(valid_cache, [[[1, {"Id": 7, "Name": "Valid"}]]])
    os.utime(valid_cache, (1000.0, 1000.0))

    # Newer 10 KB non-MasterDB cache (e.g. banner/API payload without union envelope)
    non_master_cache = base / "222222" / "content.cache"
    _write_lz4_block_array(non_master_cache, {"banner": "x" * 10_000})
    os.utime(non_master_cache, (2000.0, 2000.0))

    # Even newer corrupt/garbage 10 KB content.cache
    garbage_cache = base / "333333" / "content.cache"
    garbage_cache.parent.mkdir(parents=True, exist_ok=True)
    garbage_cache.write_bytes(b"\x00\xff" * 5_000)
    os.utime(garbage_cache, (3000.0, 3000.0))

    assert find_latest_master_cache(base) == valid_cache


def test_find_latest_master_cache_prioritizes_large_over_small(tmp_path: Path):
    base = tmp_path / "Content"

    # Large (>= 200 KB) valid MasterDataPackage cache, slightly older
    large_cache = base / "large" / "content.cache"
    _write_lz4_block_array(large_cache, [[[1, {"Id": 1, "Blob": os.urandom(205_000)}]]])
    assert large_cache.stat().st_size >= 200_000
    os.utime(large_cache, (1000.0, 1000.0))

    # Small (< 200 KB) valid-looking cache, newer
    small_cache = base / "small" / "content.cache"
    _write_lz4_block_array(small_cache, [[[1, {"Id": 1}]]])
    assert small_cache.stat().st_size < 200_000
    os.utime(small_cache, (2000.0, 2000.0))

    assert find_latest_master_cache(base) == large_cache


def test_load_master_db_falls_back_to_existing_json_on_decode_error(tmp_path: Path):
    schema_path = tmp_path / "schema.json"
    schema_path.write_text(
        json.dumps(
            {
                "union_map": {"1": "CharacterMaster"},
                "schemas": {"CharacterMaster": {"Id": "Id", "Name": "Name"}},
                "enums": {},
            }
        ),
        encoding="utf-8",
    )

    out_json = tmp_path / "master_cache" / "master_db.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(
        json.dumps(
            {
                "_meta": {"source_path": "old", "source_mtime": 1.0, "source_size": 10},
                "tables": {"CharacterMaster": [{"Id": 42, "Name": "CachedChar"}]},
            }
        ),
        encoding="utf-8",
    )

    corrupt_src = tmp_path / "content.cache"
    corrupt_src.write_bytes(b"corrupt mid-write bytes")

    db = load_master_db(
        cache_path=corrupt_src,
        out_cache_path=out_json,
        schema_path=schema_path,
    )
    assert db.tables["CharacterMaster"] == [{"Id": 42, "Name": "CachedChar"}]
