"""Display encodings and document wrappers must preserve the exact signed packet."""

import base64
import hashlib
import io
import sys
from pathlib import Path

import pytest

from kelid import cli, klp, text_codec, tools
from kelid.container import ContainerError
from kelid.fileformat import MAGIC, unpack_file
from kelid.message_export import TEXT_FORMATS, render_message
from kelid.persian_encoder import ALPHABET
from kelid.service import KelidService

VECTORS = Path(__file__).parents[1] / "protocol" / "klp-1.0" / "vectors"
PACKET = (VECTORS / "signed.kelid").read_bytes()
INNER = unpack_file(PACKET)[0]
request = KelidService.tools_request


@pytest.mark.parametrize("encoding", text_codec.ENCODINGS)
def test_signed_message_documents(encoding):
    armor = text_codec.encode_text_armor(INNER, encoding)
    assert armor.startswith("-----آغاز نوشته های رمزنگاری شده | سامانه کلید ابینوت -----\n")
    if encoding == "persian":
        assert armor == text_codec.encode_text_armor(INNER)
        assert all(len(char) == 1 and char in ALPHABET for char in armor.splitlines()[1].split(" "))
    assert klp.read_envelope(armor.replace("\n", "\r\n").encode())[0] == INNER
    for ext in TEXT_FORMATS:
        result = request("export", {"armor": armor, "format": ext})
        document = base64.b64decode(result["data"], validate=True)
        assert armor.encode() in document
        assert klp.read_envelope(document)[0] == INNER
        assert klp.inspect(document)["signature_valid"]
        with pytest.raises(ContainerError):
            klp.inspect(document[:-8])


def test_read_old_armor_and_reject_invalid_or_ambiguous_exports():
    assert klp.read_envelope((VECTORS / "signed.asc").read_bytes())[0] == INNER
    armor = text_codec.encode_text_armor(INNER, "base64")
    for bad in (armor[1:], armor + armor, armor.replace("\n", "\n<q>", 1),
                text_codec.encode_text_armor(INNER[:-1]), text_codec.encode_text_armor(b"plaintext")):
        with pytest.raises(ValueError):
            render_message(bad, "html")
    with pytest.raises(ValueError):
        render_message(armor, "kelid")
    pdf = render_message(armor, "pdf")
    with pytest.raises(ContainerError):
        klp.read_envelope(pdf + pdf)


@pytest.mark.parametrize("data,expected", [(b"", ""), (b"\x00\x00", "11"), (b"\x00a", "12g"),
                                            (b"Hello World", "JxF12TrwUP45BMd")])
def test_base58_interoperability(data, expected):
    assert text_codec.encode_bytes(data, "base58") == expected
    assert text_codec.decode_bytes(expected, "base58") == data


def test_reject_bad_modes_digits_and_oversize_base58():
    for mode, text in [("base58", "O0Il"), ("base64", "Zh=="), ("base64", "_"), ("base32", "A")]:
        with pytest.raises(ValueError):
            text_codec.decode_bytes(text, mode)
    with pytest.raises(ValueError):
        text_codec.encode_bytes(b"z" * (text_codec.MAX_BASE58 + 1), "base58")
    with pytest.raises(ValueError):
        text_codec.decode_bytes("1" * (text_codec.MAX_BASE58 + 1), "base58")


def test_base42_full_limit_and_rejected_inputs():
    text = "🙂" * (tools.MAX_TEXT // 4)
    encoded = request("encode", {"text": text})
    assert encoded["encoding"] == "persian"
    assert len(encoded["text"].encode()) == tools.MAX_ENCODED - 1
    assert request("decode", encoded)["text"] == text
    for action, body in [("encode", {"text": text + "0"}), ("encode", {"text": "\ud800"}),
                         ("encode", {"text": "secret", "path": "key"}), ("decode", {"text": "secret"})]:
        with pytest.raises(ValueError) as err:
            request(action, body)
        assert "secret" not in str(err.value)


def test_inspector_binary_limit_and_invalid_base64():
    info = request("inspect-file", {"data": base64.b64encode(PACKET).decode()})
    assert info["kelid"]["file_type"] == "ENCRYPTED_CONTAINER"
    assert info["kelid"]["label"] == "بستهٔ رمزشده"
    for raw in (b"", bytes(range(256)) * (tools.MAX_BINARY // 256)):
        result = request("inspect-file", {"data": base64.b64encode(raw).decode()})
        assert result == {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "kelid": None}
    for data in ("?", "💡", base64.b64encode(raw + b"0").decode()):
        with pytest.raises(ValueError):
            request("inspect-file", {"data": data})


@pytest.mark.parametrize(("text", "words", "lines"), [
    ("", 0, 0), ("   ", 0, 1), ("سلام\r\nدنیا 🙂\n", 3, 2), ("می‌روم\t123", 2, 1),
])
def test_text_stats_and_hash(text, words, lines):
    assert request("stats", {"text": text}) == {
        "bytes": len(text.encode()), "characters": len(text), "words": words, "lines": lines,
    }
    assert request("hash", {"text": text})["sha256"] == hashlib.sha256(text.encode()).hexdigest()
    for invalid in [{"text": "a" * (tools.MAX_TEXT + 1)}, {"data": ""}, {"text": text, "operation": "encode"}]:
        with pytest.raises(ValueError):
            request("stats", invalid)


def test_cli_exports_document_or_raw_binary_and_protects_note(tmp_path, monkeypatch):
    password = "Example passphrase for messages! 2026"
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: password)
    args = ["kelid", "--data-dir", str(tmp_path), "encrypt-message", "--password-mode", "--encoding", "base58"]
    for ext in ("md", "kelid"):
        path = tmp_path / f"message.{ext}"
        monkeypatch.setattr(sys, "argv", [*args, "--output", str(path)])
        monkeypatch.setattr(sys, "stdin", io.StringIO("نوشتهٔ من"))
        cli.main()
        data = path.read_bytes()
        assert data.startswith(MAGIC if ext == "kelid" else b"```text\n")
        assert KelidService(tmp_path).decrypt(data, password)["message"] == "نوشتهٔ من"
    note = tmp_path / "note.txt"
    note.write_text("note", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [*args, "-o", str(note), "--note-file", str(note), "--force"])
    with pytest.raises(SystemExit):
        cli.main()
    assert note.read_bytes() == b"note"
