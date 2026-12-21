from pathlib import Path
import io

import pytest

from kelid.cli import _kelid_output_path


def test_all_portable_exports_use_the_single_kelid_suffix(tmp_path: Path):
    assert _kelid_output_path(tmp_path / 'public-key.kpub').name == 'public-key.kelid'
    assert _kelid_output_path(tmp_path / 'private-key.kkey').name == 'private-key.kelid'
    assert _kelid_output_path(tmp_path / 'statement.kstatement').name == 'statement.kelid'
    assert _kelid_output_path(tmp_path / 'backup').name == 'backup.kelid'
    assert _kelid_output_path(tmp_path / 'named.kelid').name == 'named.kelid'


def test_atomic_write_never_removes_a_competing_writer_file(tmp_path: Path, monkeypatch):
    import errno

    from kelid import cli
    from kelid.vault import VaultError

    destination = tmp_path / 'race.kelid'

    def competing_link(source, target):
        Path(target).write_bytes(b'written by another process')
        raise OSError(errno.EPERM, 'hard links are unavailable')

    monkeypatch.setattr(cli.os, 'link', competing_link)
    try:
        cli._atomic_write(destination, b'our output', overwrite=False)
    except VaultError:
        pass
    else:
        raise AssertionError('the pre-existing target must not be overwritten')

    assert destination.read_bytes() == b'written by another process'


def test_cli_reads_current_kelid_envelope(tmp_path: Path):
    from kelid.cli import _read_container
    from kelid.fileformat import pack_file

    source = tmp_path / "sample.kelid"
    source.write_bytes(pack_file("ENCRYPTED_CONTAINER", b"container-payload"))
    assert _read_container(source) == b"container-payload"


def test_checked_output_rejects_a_damaged_signed_binary_bundle(tmp_path: Path):
    from kelid.cli import _write_checked_kelid
    from kelid.container import build_payload, encode_container
    from kelid.crypto import generate_keyset
    from kelid.fileformat import pack_file
    from kelid.vault import VaultError

    signer = generate_keyset()
    payload = build_payload(kind="message", message="سلام")
    container = encode_container(
        payload,
        password="Independent binary check passphrase 2026!",
        signer=signer,
    )
    damaged = bytearray(pack_file("ENCRYPTED_CONTAINER", container))
    damaged[-1] ^= 1

    with pytest.raises(VaultError):
        _write_checked_kelid(tmp_path / "damaged.kelid", bytes(damaged), "ENCRYPTED_CONTAINER")
    assert not (tmp_path / "damaged.kelid").exists()


def test_cli_message_and_private_note_are_read_outside_argv(tmp_path: Path, monkeypatch):
    from kelid import cli
    from kelid.service import KelidService

    password = "Independent package password 2026!"
    note = tmp_path / "private-note.txt"
    note.write_text("private note", encoding="utf-8")
    output = tmp_path / "message.kelid"
    monkeypatch.setattr(cli.sys, "argv", [
        "kelid", "--data-dir", str(tmp_path / "vault"), "encrypt-message",
        "--password-mode", "--note-file", str(note), "--output", str(output),
    ])
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO("private message"))
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: password)

    cli.main()
    result = KelidService(tmp_path / "vault").decrypt(cli._read_container(output), password)
    assert result["message"] == "private message"
    assert result["private_notes"] == ["private note"]

    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["encrypt-message", "private message", "--password-mode"])
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["encrypt-file", "sample.txt", "--private-note", "private note"])

def test_cli_rejects_ambiguous_recipients_and_input_overwrite(tmp_path, monkeypatch):
    from kelid import cli
    from kelid.vault import VaultError
    from types import SimpleNamespace

    service = SimpleNamespace(state=lambda: {
        "groups": [{"name": "Cloud", "uuid": "group"}],
        "contacts": [{"reminder": "cloud", "uuid": "contact"}],
    })
    with pytest.raises(VaultError, match="مبهم"):
        cli._resolve_local_ids(service, ["Cloud"])
    source = tmp_path / "source.kelid"
    source.write_bytes(b"keep this")
    monkeypatch.setattr(cli.sys, "argv", [
        "kelid", "--data-dir", str(tmp_path / "vault"), "encrypt-file", str(source),
        "--password-mode", "--force", "--output", str(source.with_suffix(".txt")),
    ])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2
    assert source.read_bytes() == b"keep this"


def test_restore_preflights_all_names_before_writing(tmp_path):
    from kelid.cli import _write_decrypted_files
    from kelid.vault import VaultError

    (tmp_path / "existing").write_bytes(b"original")
    files = [{"name": n, "data": b"new"} for n in ("first", "existing")]
    with pytest.raises(VaultError):
        _write_decrypted_files({"files": files}, tmp_path)
    assert not (tmp_path / "first").exists()
    assert (tmp_path / "existing").read_bytes() == b"original"
