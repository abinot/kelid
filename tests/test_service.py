from pathlib import Path

import pytest

from kelid.service import KelidService
from kelid.vault import VaultError


def test_account_contact_key_and_message_flow(tmp_path: Path):
    service_a = KelidService(tmp_path / "a")
    service_b = KelidService(tmp_path / "b")
    a = service_a.create_account("باران", "", "Passphrase A with several words 2026!", "Passphrase A with several words 2026!", True, True)
    b = service_b.create_account("کاج", "", "Passphrase B with several words 2026!", "Passphrase B with several words 2026!", True, True)
    bundle_b = service_b.export_public_key()
    service_a.add_contact("چشمه", bundle_b)
    contact_id = service_a.state()["contacts"][0]["uuid"]
    encrypted = service_a.encrypt_message("سلام از Kelid", "recipients", [contact_id], sign_message=True)
    service_b.lock()
    service_b.unlock_account("کاج", "Passphrase B with several words 2026!")
    raw = encrypted["bytes"]
    import base64
    result = service_b.decrypt(base64.b64decode(raw))
    assert result["message"] == "سلام از Kelid"
    assert result["signature"]["valid"] is True


def test_backup_and_keyset_import(tmp_path: Path):
    service = KelidService(tmp_path)
    service.create_account("ابر", "", "Strong backup passphrase 2026!", "Strong backup passphrase 2026!", True, True)
    backup = service.export_backup("Different backup passphrase 2026!")
    service.add_keyset("مهتاب", "private")
    exported = service.export_keyset(service.state()["selected_keyset_uuid"], "Export key passphrase 2026!")
    service.import_keyset(exported, "Export key passphrase 2026!", "سنگ")
    assert len(service.state()["keysets"]) == 3
    imported_id = service.state()["selected_keyset_uuid"]
    assert service.accounts()[0]["fingerprint"] == next(
        item["fingerprint"] for item in service.state()["keysets"] if item["uuid"] == imported_id
    )
    service.lock()
    service.unlock_account("ابر", "Strong backup passphrase 2026!")
    assert service.state()["selected_keyset_uuid"] == imported_id

    restored = KelidService(tmp_path / "restored")
    restored.import_backup(backup, "Different backup passphrase 2026!", "باران", "New vault passphrase 2026!")
    assert restored.state()["unlocked"]
    assert len(restored.state()["keysets"]) == 1
    assert restored.accounts()[0]["public_bundle"]


def test_key_transition_is_opt_in_and_signed_by_both_keysets(tmp_path: Path):
    import hashlib
    import json

    from kelid.crypto import b64d, load_ed_public

    service = KelidService(tmp_path)
    service.create_account(
        "باران", "", "Strong transition passphrase 2026!", "Strong transition passphrase 2026!", True, True
    )
    old_uuid = service.state()["keysets"][0]["uuid"]
    service.rotate_keyset(old_uuid, "کاج", "")
    new_uuid = service.state()["selected_keyset_uuid"]
    raw_statement = service.export_key_transition(old_uuid, new_uuid)
    from kelid.fileformat import unpack_file
    inner_statement, envelope = unpack_file(raw_statement, expected_type="KEY_STATEMENT")
    assert envelope["file_type"] == "KEY_STATEMENT"
    statement = json.loads(inner_statement.decode())
    verified = service.verify_key_transition(raw_statement)
    assert verified["valid"] is True
    assert verified["statement_version"] == 2
    assert verified["migration_reason"] == "به‌روزرسانی ساختار یا نسل کلید"
    core = {k: v for k, v in statement.items() if k not in {"new_key_possession", "old_key_authorization"}}
    canonical = json.dumps(core, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(b"KELID-KEY-TRANSITION-v2" + canonical).digest()
    new_proof = b64d(statement["new_key_possession"])
    old_auth = b64d(statement["old_key_authorization"])
    keysets = {k["uuid"]: k for k in service.data["keysets"]}
    load_ed_public(b64d(keysets[new_uuid]["ed25519_public"])).verify(
        new_proof, b"KELID-NEW-KEY-POSSESSION-v2" + digest
    )
    load_ed_public(b64d(keysets[old_uuid]["ed25519_public"])).verify(
        old_auth, b"KELID-OLD-KEY-AUTHORIZATION-v2" + digest + new_proof
    )
    statement["new_key_possession"] = "A" * 88
    from kelid.fileformat import pack_file
    tampered_statement = pack_file("KEY_STATEMENT", json.dumps(statement).encode())
    with pytest.raises(ValueError):
        service.verify_key_transition(tampered_statement)


def test_key_rotation_keeps_old_generation_and_separates_identity_link(tmp_path: Path):
    service = KelidService(tmp_path)
    service.create_account(
        "باران", "", "Strong rotation passphrase 2026!", "Strong rotation passphrase 2026!", True, True
    )
    old = service.state()["keysets"][0]
    result = service.rotate_keyset(old["uuid"], "چنار", "")
    assert len(result["keysets"]) == 2
    old_after = next(k for k in result["keysets"] if k["uuid"] == old["uuid"])
    new_after = next(k for k in result["keysets"] if k["uuid"] != old["uuid"])
    assert old_after["status"] == "historical"
    assert old_after["generation"] == 1
    assert new_after["generation"] == 2
    assert new_after["selected"] is True
    assert service.data["keysets"][0]["rsa_public"] != service.data["keysets"][1]["rsa_public"]
    with pytest.raises(VaultError):
        service.select_keyset(old["uuid"])


def test_same_device_accounts_are_public_only_local_recipients(tmp_path: Path):
    root = tmp_path / 'shared-device'
    account_a = KelidService(root)
    account_b = KelidService(root)
    state_a = account_a.create_account('نامه', '', 'Independent Alpha passphrase 2026!', 'Independent Alpha passphrase 2026!', True, True)
    state_b = account_b.create_account('سرو', '', 'Independent Bravo passphrase 2026!', 'Independent Bravo passphrase 2026!', True, True)
    state_a = account_a.state()
    local = next(item for item in state_a['local_accounts'] if item['uuid'] == state_b['account_uuid'])
    recipients = account_a._resolve_recipients([local['uuid']], include_self=False)
    assert len(recipients) == 1
    assert recipients[0]['ed25519_public'] == account_b.data['keysets'][0]['ed25519_public']
    registry_raw = (root / 'registry.json').read_text('utf-8').casefold()
    assert 'private_key' not in registry_raw
    assert 'passphrase' not in registry_raw


def test_old_contact_key_remains_identifiable_after_manual_transition_acceptance(tmp_path: Path):
    import base64

    owner = KelidService(tmp_path / 'owner')
    receiver = KelidService(tmp_path / 'receiver')
    owner.create_account('دریا', '', 'Owner legacy signing passphrase 2026!', 'Owner legacy signing passphrase 2026!', True, True)
    old = owner.state()['keysets'][0]
    old_message = owner.encrypt_message(
        'پیام تاریخی', 'password', password='Shared historical message password 2026!', sign_message=True
    )
    receiver.create_account('قلم', '', 'Receiver vault passphrase 2026!', 'Receiver vault passphrase 2026!', True, True)
    receiver.add_contact('دریا', owner.export_public_key())
    contact_id = receiver.state()['contacts'][0]['uuid']
    owner.rotate_keyset(old['uuid'], 'سایه', '')
    new_id = owner.state()['selected_keyset_uuid']
    statement = owner.export_key_transition(old['uuid'], new_id)
    receiver.accept_key_transition(contact_id, statement)
    contact = next(item for item in receiver.data['contacts'] if item['uuid'] == contact_id)
    assert len(contact['key_versions']) == 2
    assert contact['key_versions'][0]['status'] == 'historical'
    result = receiver.decrypt(base64.b64decode(old_message['bytes']), password='Shared historical message password 2026!')
    assert result['signature']['valid'] is True
    assert result['signature']['sender']['name'] == 'دریا'
    assert result['signature']['sender']['key_status'] == 'historical'

    # A contact first acquired at generation 2 can still follow generation 3.
    receiver.delete_contact(contact_id)
    receiver.add_contact("دریا", owner.export_public_key())
    contact_id = receiver.state()["contacts"][0]["uuid"]
    owner.rotate_keyset(new_id, "خورشید")
    statement = owner.export_key_transition(new_id, owner.selected_keyset_uuid)
    receiver.accept_key_transition(contact_id, statement)
    current = receiver.state()["contacts"][0]
    assert [v["generation"] for v in current["key_versions"]] == [2, 3]
    receiver.set_contact_key_status(contact_id, current["fingerprint"], "revoked")
    assert receiver.state()["contacts"][0]["key_versions"][-1]["status"] == "revoked"


def test_unknown_valid_signature_is_not_promoted_to_contact_identity(tmp_path: Path):
    import base64

    owner = KelidService(tmp_path / 'owner')
    receiver = KelidService(tmp_path / 'receiver')
    owner.create_account('ناشناس', '', 'Unknown sender signing passphrase 2026!', 'Unknown sender signing passphrase 2026!', True, True)
    receiver.create_account('نامه', '', 'Known receiver vault passphrase 2026!', 'Known receiver vault passphrase 2026!', True, True)
    message = owner.encrypt_message(
        'سلام', 'password', password='Password for anonymous signed message 2026!', sign_message=True
    )
    result = receiver.decrypt(base64.b64decode(message['bytes']), password='Password for anonymous signed message 2026!')
    assert result['signature']['valid'] is True
    assert result['signature']['identity_matched'] is False
    assert result['signature']['sender'] is None
    assert result['signature']['sender_public_key']


def test_legacy_v1_key_statement_still_verifies_after_format_unification(tmp_path: Path):
    import hashlib
    import json
    from kelid.crypto import b64e, sign
    from kelid.service import load_ed_private

    service = KelidService(tmp_path)
    service.create_account(
        'سپیده', '', 'Legacy statement compatibility passphrase 2026!',
        'Legacy statement compatibility passphrase 2026!', True, True,
    )
    old = service.data['keysets'][0]
    service.rotate_keyset(old['uuid'], 'چشمه', '')
    new = service._keyset()
    core = {
        'format': 'KELID-KEY-TRANSITION', 'version': 1,
        'created_at': old['created_at'], 'old_suite': old['suite'], 'new_suite': new['suite'],
        'old_rsa_public': old['rsa_public'], 'old_ed25519_public': old['ed25519_public'],
        'new_rsa_public': new['rsa_public'], 'new_ed25519_public': new['ed25519_public'],
    }
    canonical = json.dumps(core, sort_keys=True, separators=(',', ':')).encode()
    digest = hashlib.sha256(b'KELID-KEY-TRANSITION-v1' + canonical).digest()
    new_proof = sign(load_ed_private(new), b'KELID-NEW-KEY-POSSESSION-v1' + digest)
    old_authorization = sign(load_ed_private(old), b'KELID-OLD-KEY-AUTHORIZATION-v1' + digest + new_proof)
    legacy_bytes = json.dumps({
        **core, 'new_key_possession': b64e(new_proof),
        'old_key_authorization': b64e(old_authorization),
    }, sort_keys=True, separators=(',', ':')).encode()
    verified = service.verify_key_transition(legacy_bytes)
    assert verified['valid'] is True
    assert verified['statement_version'] == 1


def test_manual_keyset_revocation_preserves_history_and_requires_an_alternative(tmp_path: Path):
    service = KelidService(tmp_path)
    service.create_account(
        'نامه', '', 'Manual key status passphrase 2026!',
        'Manual key status passphrase 2026!', True, True,
    )
    first = service.state()['keysets'][0]
    with pytest.raises(VaultError):
        service.set_keyset_status(first['uuid'], 'revoked')
    service.add_keyset('سرو', 'دسته‌کلید جایگزین')
    updated = service.set_keyset_status(first['uuid'], 'revoked')
    revoked = next(item for item in updated['keysets'] if item['uuid'] == first['uuid'])
    active = next(item for item in updated['keysets'] if item['uuid'] != first['uuid'])
    assert revoked['status'] == 'revoked'
    assert active['status'] == 'active' and active['selected'] is True
    assert any(item['uuid'] == first['uuid'] for item in service.data['keysets'])


def test_manual_contact_key_revocation_blocks_new_encryption_but_keeps_signature_history(tmp_path: Path):
    import base64

    owner = KelidService(tmp_path / 'owner')
    receiver = KelidService(tmp_path / 'receiver')
    owner.create_account(
        'دریا', '', 'Manual contact status owner 2026!',
        'Manual contact status owner 2026!', True, True,
    )
    historical_message = owner.encrypt_message(
        'پیام برای وارسی تاریخی', 'password',
        password='Historical signature envelope password 2026!', sign_message=True,
    )
    receiver.create_account(
        'نامه', '', 'Manual contact status receiver 2026!',
        'Manual contact status receiver 2026!', True, True,
    )
    receiver.add_contact('دریا', owner.export_public_key())
    contact = receiver.data['contacts'][0]
    updated = receiver.set_contact_key_status(contact['uuid'], contact['fingerprint'], 'revoked')
    assert updated['contacts'][0]['status'] == 'revoked'
    assert len(receiver.data['contacts']) == 1
    with pytest.raises(VaultError):
        receiver.encrypt_message('پیام تازه', 'recipients', [contact['uuid']])
    decrypted = receiver.decrypt(
        base64.b64decode(historical_message['bytes']),
        password='Historical signature envelope password 2026!',
    )
    assert decrypted['signature']['valid'] is True
    assert decrypted['signature']['sender']['name'] == 'دریا'
    assert decrypted['signature']['sender']['key_status'] == 'revoked'

def test_historical_keys_cannot_receive_new_files_or_be_reactivated(tmp_path):
    password = "Regression account passphrase 2026!"
    service = KelidService(tmp_path)
    service.create_account("آب", "", password, password, True, True)
    old = service.selected_keyset_uuid
    exported = service.export_keyset(old, password)
    service.rotate_keyset(old, "آفتاب")
    active = service.selected_keyset_uuid
    with pytest.raises(VaultError):
        service.encrypt_message("پیام", "recipients", [old])
    with pytest.raises(VaultError):
        service.import_keyset(exported, password, "دوباره")
    service.import_keyset(service.export_keyset(old, password), password, "قدیمی")
    assert service.selected_keyset_uuid == active
    assert service.state()["keysets"][-1]["status"] == "historical"


def test_import_failure_keeps_registry_and_keys_intact(tmp_path):
    import json
    from kelid.crypto import encrypt_small_blob

    password = "Regression backup passphrase 2026!"
    service = KelidService(tmp_path)
    service.create_account("درخت", "", password, password, True, True)
    before = service.state()
    invalid = dict(service.data["keysets"][0], ed25519_public="AAAA")
    with pytest.raises(ValueError):
        service.import_keyset(encrypt_small_blob(password, json.dumps(invalid).encode(),
                                                b"private-keyset-v1"), password, "باران")
    bad_backup = encrypt_small_blob(password, b'{"keysets":[]}', b"account-backup-v1")
    with pytest.raises(VaultError):
        service.import_backup(bad_backup, password, "رود", password)
    with pytest.raises(ValueError):
        service.import_backup(service.export_backup(password), "wrong", "رود", password)
    assert service.state() == before
    assert len(list(tmp_path.glob("*.kvlt"))) == 1
