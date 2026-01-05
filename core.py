# core.py
import base64
import os
import hashlib
import json
import struct
from typing import Tuple, Union

from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.backends import default_backend

core = "1.0.0"  # version

# ------------------------
# Encoding helpers (no external deps)
# ------------------------
B58_ALPHABET = b"123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
B62_ALPHABET = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def _int_from_bytes(b: bytes) -> int:
    return int.from_bytes(b, "big")


def _int_to_bytes(i: int) -> bytes:
    # variable length
    return i.to_bytes((i.bit_length() + 7) // 8 or 1, "big")


def encode_base58(b: bytes) -> str:
    # Big integer conversion
    n = _int_from_bytes(b)
    if n == 0:
        return B58_ALPHABET[:1].decode()
    out = bytearray()
    base = len(B58_ALPHABET)
    while n:
        n, rem = divmod(n, base)
        out.append(B58_ALPHABET[rem])
    # leading zero bytes
    pad = 0
    for c in b:
        if c == 0:
            pad += 1
        else:
            break
    return (B58_ALPHABET[0:1] * pad + out[::-1]).decode()


def decode_base58(s: str) -> bytes:
    n = 0
    base = len(B58_ALPHABET)
    idx = {c: i for i, c in enumerate(B58_ALPHABET)}
    for ch in s.encode():
        n = n * base + idx[ch]
    # calc leading pad
    pad = 0
    for ch in s.encode():
        if ch == B58_ALPHABET[0]:
            pad += 1
        else:
            break
    out = _int_to_bytes(n)
    return (b"\x00" * pad) + out


def encode_base62(b: bytes) -> str:
    n = _int_from_bytes(b)
    if n == 0:
        return chr(B62_ALPHABET[0]).encode().decode()
    out = bytearray()
    base = len(B62_ALPHABET)
    while n:
        n, rem = divmod(n, base)
        out.append(B62_ALPHABET[rem])
    # leading zero bytes
    pad = 0
    for c in b:
        if c == 0:
            pad += 1
        else:
            break
    return (B62_ALPHABET[0:1] * pad + out[::-1]).decode()


def decode_base62(s: str) -> bytes:
    n = 0
    base = len(B62_ALPHABET)
    idx = {c: i for i, c in enumerate(B62_ALPHABET)}
    for ch in s.encode():
        n = n * base + idx[ch]
    pad = 0
    for ch in s.encode():
        if ch == B62_ALPHABET[0]:
            pad += 1
        else:
            break
    out = _int_to_bytes(n)
    return (b"\x00" * pad) + out


# base85 via python stdlib (faster)
def encode_base85(b: bytes) -> str:
    return base64.b85encode(b).decode()


def decode_base85(s: str) -> bytes:
    return base64.b85decode(s.encode())


# fallback base64
def encode_base64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def decode_base64(s: str) -> bytes:
    return base64.b64decode(s.encode())


# ------------------------
# Crypto primitives (RSA wrap + AES-GCM)
# ------------------------
class RSAOperations:
    @staticmethod
    def generate_keys() -> Tuple[rsa.RSAPrivateKey, rsa.RSAPublicKey]:
        private_key = rsa.generate_private_key(
            public_exponent=65537, key_size=2048, backend=default_backend()
        )
        public_key = private_key.public_key()
        return private_key, public_key

    @staticmethod
    def save_key(key, path: str, is_private: bool):
        if is_private:
            key_bytes = key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        else:
            key_bytes = key.public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        with open(path, "wb") as f:
            f.write(key_bytes)

    @staticmethod
    def load_public_key(pem_data: str):
        return serialization.load_pem_public_key(pem_data.encode(), backend=default_backend())

    @staticmethod
    def load_private_key(pem_data: str):
        return serialization.load_pem_private_key(pem_data.encode(), password=None, backend=default_backend())


class CryptoHandler:
    """
    Hybrid encrypt/decrypt with flexible output encoding and metadata header.

    Usage:
      payload_bytes = CryptoHandler.full_encrypt(public_pem_str, message_str, encode='base64')
      # payload_bytes is bytes: meta_json_utf8 + b'\n\n' + body_bytes (body_bytes may be binary or ASCII depending on encode)
      # To display in text UI we can use CryptoHandler.preview_text(payload_bytes) which returns a Unicode string for preview.

      message = CryptoHandler.full_decrypt(private_pem_str, payload_bytes_or_str)
    """

    @staticmethod
    def _encode_body(body: bytes, encode: str) -> Tuple[bytes, str]:
        """
        Return (body_bytes_to_attach, display_string_for_preview)
        - If encode == 'none' -> body_bytes = body (raw binary), preview_str = base85(body)
        - else -> body_bytes = ascii bytes of encoded form, preview_str = encoded str
        """
        encode = (encode or "base64").lower()
        if encode == "none":
            preview = encode_base85(body)
            return body, preview
        elif encode == "base58":
            s = encode_base58(body)
            return s.encode("ascii"), s
        elif encode == "base62":
            s = encode_base62(body)
            return s.encode("ascii"), s
        elif encode == "base85":
            s = encode_base85(body)
            return s.encode("ascii"), s
        else:  # default base64
            s = encode_base64(body)
            return s.encode("ascii"), s

    @staticmethod
    def _decode_body(body_bytes: bytes, encode: str) -> bytes:
        encode = (encode or "base64").lower()
        if encode == "none":
            # body_bytes is raw binary
            return body_bytes
        text = body_bytes.decode("ascii")
        if encode == "base58":
            return decode_base58(text)
        if encode == "base62":
            return decode_base62(text)
        if encode == "base85":
            return decode_base85(text)
        return decode_base64(text)

    @staticmethod
    def full_encrypt(public_key_pem: str, message: str, encode: str = "base64") -> bytes:
        """
        Returns bytes payload ready for transmission:
          meta_json_utf8 + b'\n\n' + body_bytes

        meta includes: rsa, aes, ecc, hash, encode, version
        """
        public_key = RSAOperations.load_public_key(public_key_pem)

        # 1) ephemeral AES key
        aes_key = os.urandom(32)

        # 2) AES-GCM encrypt (nonce + ciphertext||tag)
        aesgcm = AESGCM(aes_key)
        nonce = os.urandom(12)
        ct_and_tag = aesgcm.encrypt(nonce, message.encode("utf-8"), None)

        # 3) RSA wrap AES key
        encrypted_key = public_key.encrypt(
            aes_key,
            padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
        )

        # 4) pack binary payload (compact)
        # [2 bytes len][encrypted_key][12 nonce][ciphertext||tag]
        packed = struct.pack(">H", len(encrypted_key)) + encrypted_key + nonce + ct_and_tag

        # 5) encode body according to requested encoding
        body_bytes, preview_str = CryptoHandler._encode_body(packed, encode)

        # 6) metadata (unencrypted)
        meta = {
            "rsa": "yes 2048",
            "aes": "yes(aes-gcm) with rand key",
            "ecc": "no",
            "hash": "sha256",
            "encode": encode,
            "version": core,
            "body_len": len(body_bytes),
        }
        meta_json = json.dumps(meta, separators=(",", ":"), ensure_ascii=False)

        # final payload: meta_json (utf-8) + two newlines + body_bytes
        payload = meta_json.encode("utf-8") + b"\n\n" + body_bytes
        return payload

    @staticmethod
    def preview_text(payload: bytes) -> str:
        """
        Produce a UTF-8 preview suitable to show in GUI text box.
        If body is binary (encode == "none"), preview uses base85 on the body.
        """
        if isinstance(payload, str):
            payload = payload.encode()
        # split meta and body
        if b"\n\n" not in payload:
            return "<invalid payload>"
        meta_raw, body = payload.split(b"\n\n", 1)
        meta = json.loads(meta_raw.decode("utf-8"))
        encode = meta.get("encode", "base64")
        if encode == "none":
            body_preview = encode_base85(body)
        elif encode == "base58":
            body_preview = body.decode("ascii")
        elif encode == "base62":
            body_preview = body.decode("ascii")
        elif encode == "base85":
            body_preview = body.decode("ascii")
        else:
            body_preview = body.decode("ascii")
        return meta_raw.decode("utf-8") + "\n\n" + body_preview

    @staticmethod
    def full_decrypt(private_key_pem: str, payload: Union[bytes, str]) -> str:
        """
        Accepts either:
          - bytes as produced by full_encrypt (meta + '\n\n' + body)
          - str (text) where body is ASCII encoded (base64/base85/...)
        Uses meta's 'encode' to decode body, unpacks binary, RSA-unwraps AES key then AES-GCM-decrypts.
        Returns plaintext string.
        """
        if isinstance(payload, str):
            payload = payload.encode("utf-8")

        if b"\n\n" not in payload:
            raise ValueError("payload missing metadata separator")

        meta_raw, body = payload.split(b"\n\n", 1)
        meta = json.loads(meta_raw.decode("utf-8"))
        encode = meta.get("encode", "base64")

        # decode body according to encode
        packed = CryptoHandler._decode_body(body, encode)

        # unpack: first 2 bytes = len of encrypted_key
        if len(packed) < 2:
            raise ValueError("invalid packed length")
        key_len = struct.unpack(">H", packed[:2])[0]
        if len(packed) < 2 + key_len + 12:
            raise ValueError("packed too short")
        offset = 2
        encrypted_key = packed[offset : offset + key_len]
        offset += key_len
        nonce = packed[offset : offset + 12]
        offset += 12
        ct_and_tag = packed[offset:]

        # unwrap AES key with RSA
        private_key = RSAOperations.load_private_key(private_key_pem)
        aes_key = private_key.decrypt(
            encrypted_key,
            padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
        )

        # decrypt AES-GCM
        aesgcm = AESGCM(aes_key)
        plain = aesgcm.decrypt(nonce, ct_and_tag, None)
        return plain.decode("utf-8")
