import sys

import pytest

from kelid.cli import main


def test_cli_encode_and_decode_persian_base42(monkeypatch, capsys):
    text = "پیام آزمایشی با نیم‌فاصله 👋"
    monkeypatch.setattr(sys, "argv", ["kelid", "encode-persian"])
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(text))
    main()
    encoded = capsys.readouterr().out
    assert encoded
    assert all(len(char) == 1 and ("ا" <= char <= "ی" or "۰" <= char <= "۹") for char in encoded.split(" "))

    monkeypatch.setattr(sys, "argv", ["kelid", "decode-persian"])
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(encoded))
    main()
    assert capsys.readouterr().out == text


def test_cli_rejects_invalid_persian_base42(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["kelid", "decode-persian"])
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO("نامعتبر"))
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2

@pytest.mark.parametrize("encoding", ["utf-8", "cp1256", "utf-16-le"])
def test_cli_preserves_redirected_text_bytes(encoding, monkeypatch):
    import io

    original = "سلام\r\n  مثال\r".encode(encoding)
    data = original
    for command in ("encode-persian", "decode-persian"):
        with monkeypatch.context() as patch:
            output = io.BytesIO()
            patch.setattr(sys, "argv", ["kelid", command, "--encoding", encoding])
            patch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(data), encoding="utf-8"))
            patch.setattr(sys, "stdout", io.TextIOWrapper(output, encoding="utf-8"))
            main()
            data = output.getvalue()
    assert data == original
