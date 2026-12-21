import hashlib
import json

import pytest

from kelid.container import CHUNK_SIZE
from kelid.transfer import TransferError, join_file, split_file


def test_split_and_join_crosses_real_70_mib_boundary(tmp_path):
    source = tmp_path / "source" / "large.kelid"
    source.parent.mkdir()
    with source.open("wb") as stream:
        stream.write(b"KELID-FILE\x00\x02")
        stream.seek(CHUNK_SIZE)
        stream.write(b"Z")
    manifest = split_file(source, tmp_path / "parts")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert [part["size"] for part in data["parts"]] == [CHUNK_SIZE, 1]
    assert all((manifest.parent / part["name"]).stat().st_size <= CHUNK_SIZE for part in data["parts"])
    restored = join_file(manifest, tmp_path / "restored" / "large.kelid")
    assert restored.stat().st_size == source.stat().st_size
    assert hashlib.sha256(restored.read_bytes()).digest() == hashlib.sha256(source.read_bytes()).digest()


def test_join_rejects_corrupt_part_without_exposing_output(tmp_path):
    source = tmp_path / "source.kelid"
    source.write_bytes(b"KELID-FILE\x00\x02" + b"secret" * 100)
    manifest = split_file(source, tmp_path / "parts", part_size=100)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    part = manifest.parent / data["parts"][1]["name"]
    with part.open("r+b") as stream:
        stream.write(b"X")
    output = tmp_path / "restored.kelid"
    with pytest.raises(TransferError, match="هش"):
        join_file(manifest, output)
    assert not output.exists()


def test_join_rejects_malicious_manifest_filename(tmp_path):
    manifest = tmp_path / "parts.json"
    manifest.write_text(json.dumps({
        "format": "KELID-PARTS", "version": 1, "filename": "../escape.kelid",
        "size": 1, "part_size": 1, "sha256": "0" * 64,
        "parts": [{"name": "../escape.kelid.part00001", "size": 1, "sha256": "0" * 64}],
    }), encoding="utf-8")
    with pytest.raises(TransferError):
        join_file(manifest)
