from pathlib import Path

import pytest

from kelid.large_file import decrypt_large_file, encrypt_large_file
from kelid.service import KelidService


PASSWORD = "Independent large file passphrase 2026!"


def test_password_large_file_round_trip_and_corruption_rejection(tmp_path: Path):
    source = tmp_path / "original.bin"
    source.write_bytes(b"binary\x00data" * 1000)
    service = KelidService(tmp_path / "vault")
    manifest = encrypt_large_file(service, source, tmp_path / "parts", mode="password", password=PASSWORD)
    restored = decrypt_large_file(service, manifest, tmp_path / "restored.bin", password=PASSWORD)
    assert restored.read_bytes() == source.read_bytes()

    part = tmp_path / "parts" / "part-00001.kelid"
    damaged = bytearray(part.read_bytes())
    damaged[-1] ^= 1
    part.write_bytes(damaged)
    rejected = tmp_path / "rejected.bin"
    with pytest.raises(ValueError):
        decrypt_large_file(service, manifest, rejected, password=PASSWORD)
    assert not rejected.exists()


def test_recipient_large_file_round_trip(tmp_path: Path):
    password = "Independent recipient account passphrase 2026!"
    service = KelidService(tmp_path / "vault")
    service.create_account("باران", "", password, password, True, True)
    source = tmp_path / "source.bin"
    source.write_bytes(b"recipient bytes" * 1000)
    manifest = encrypt_large_file(
        service, source, tmp_path / "parts", mode="recipients",
        include_self=True, sign_message=True,
    )
    service.lock()
    service.unlock_account("باران", password)
    restored = decrypt_large_file(service, manifest, tmp_path / "restored.bin")
    assert restored.read_bytes() == source.read_bytes()


def test_cli_large_file_password_workflow(tmp_path: Path, monkeypatch):
    from kelid import cli

    source = tmp_path / "cli-source.bin"
    source.write_bytes(b"CLI binary\x00" * 1000)
    parts = tmp_path / "cli-parts"
    prompts = iter([PASSWORD, PASSWORD, PASSWORD])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(prompts))
    monkeypatch.setattr(cli.sys, "argv", [
        "kelid", "--data-dir", str(tmp_path / "vault"),
        "encrypt-large-file", str(source), "--password-mode", "--output-dir", str(parts),
    ])
    cli.main()
    restored = tmp_path / "cli-restored.bin"
    monkeypatch.setattr(cli.sys, "argv", [
        "kelid", "--data-dir", str(tmp_path / "vault"),
        "decrypt-large-file", str(parts / "manifest.kelid"), "--output", str(restored),
    ])
    cli.main()
    assert restored.read_bytes() == source.read_bytes()

@pytest.mark.parametrize("size", [0, 16, 17, 50])
def test_large_file_exact_boundaries(tmp_path, monkeypatch, size):
    from kelid import large_file

    monkeypatch.setattr(large_file, "PART_PLAINTEXT_SIZE", 16)
    service = KelidService(tmp_path / "vault")
    source = tmp_path / "manifest.kelid"
    source.write_bytes(bytes(range(size)))
    manifest = encrypt_large_file(service, source, tmp_path / "parts", mode="password", password=PASSWORD)
    restored = decrypt_large_file(service, manifest, password=PASSWORD)
    assert restored.read_bytes() == source.read_bytes()
    assert manifest != restored


def test_changed_input_does_not_publish_manifest_or_delete_other_files(tmp_path, monkeypatch):
    from kelid.transfer import TransferError

    service = KelidService(tmp_path / "vault")
    source = tmp_path / "original"
    source.write_bytes(b"initial")
    parts = tmp_path / "parts"
    real_encrypt = service.pack_checked_container

    def concurrent_change(*args, **kwargs):
        source.write_bytes(b"changed during encryption")
        (parts / "unrelated").write_bytes(b"keep")
        monkeypatch.setattr(service, "pack_checked_container", real_encrypt)
        return real_encrypt(*args, **kwargs)

    monkeypatch.setattr(service, "pack_checked_container", concurrent_change)
    with pytest.raises(TransferError, match="تغییر"):
        encrypt_large_file(service, source, parts, mode="password", password=PASSWORD)
    assert [p.name for p in parts.iterdir()] == ["unrelated"]
    assert (parts / "unrelated").read_bytes() == b"keep"


def test_late_failure_leaves_no_partial_plaintext(tmp_path, monkeypatch):
    from kelid import large_file

    monkeypatch.setattr(large_file, "PART_PLAINTEXT_SIZE", 16)
    service = KelidService(tmp_path / "vault")
    source = tmp_path / "source.bin"
    source.write_bytes(bytes(range(40)))
    manifest = encrypt_large_file(service, source, tmp_path / "parts", mode="password", password=PASSWORD)
    (manifest.parent / "part-00003.kelid").unlink()
    with pytest.raises(ValueError):
        decrypt_large_file(service, manifest, tmp_path / "restored", password=PASSWORD)
    assert not (tmp_path / "restored").exists()
    assert not list(tmp_path.glob(".kelid-large-*"))

def test_local_recipient_rotation_during_transfer_keeps_one_recipient(tmp_path, monkeypatch):
    from kelid import large_file

    monkeypatch.setattr(large_file, "PART_PLAINTEXT_SIZE", 16)
    sender, receiver = KelidService(tmp_path), KelidService(tmp_path)
    sender.create_account("باد", "", PASSWORD, PASSWORD, True, True)
    receiver.create_account("ابر", "", PASSWORD, PASSWORD, True, True)
    original = receiver.selected_keyset_uuid
    source = tmp_path / "sample.bin"
    source.write_bytes(bytes(range(35)))
    write = large_file._write_part

    def rotate_once(path, raw, created):
        write(path, raw, created)
        if path.name == "part-00001.kelid":
            receiver.rotate_keyset(original, "باران")

    monkeypatch.setattr(large_file, "_write_part", rotate_once)
    manifest = encrypt_large_file(sender, source, tmp_path / "parts", mode="recipients",
                                  recipients=[receiver.account_uuid], sign_message=True)
    for path in manifest.parent.glob("*.kelid"):
        from kelid.container import decrypt_container
        from kelid.fileformat import unpack_file

        inner, _ = unpack_file(path.read_bytes())
        _, info = decrypt_container(inner, keysets=[receiver._keyset(original)])
        assert info["signature"]["valid"]
    restored = decrypt_large_file(receiver, manifest, tmp_path / "restored.bin")
    assert restored.read_bytes() == source.read_bytes()
