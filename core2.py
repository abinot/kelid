import os
import hashlib
import hmac
import base58
import time
import matplotlib.pyplot as plt
import numpy as np

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.backends import default_backend


class P_ENCRYPTION:
    """Handles hybrid encryption using AES and RSA"""
    def __init__(self):
        self.p_hash = P_HASH()
        self.p_rsa = P_RSA()

    def encrypt(self, data: str, public_key) -> str:
        aes_key = os.urandom(32)
        encrypted_aes_key = self.p_rsa.rsa_encrypt(public_key, aes_key)
        encrypted_data = P_AES(aes_key).encrypt(data)
        
        combined = (
            base58.b58encode(encrypted_aes_key).decode('utf-8') + "|" +
            base58.b58encode(encrypted_data).decode('utf-8') + "|" +
            self.p_hash.hash(data)
        )
        return combined

    def decrypt(self, encoded_combined: str, private_key) -> str:
        try:
            parts = encoded_combined.split("|")
            encrypted_aes_key = base58.b58decode(parts[0])
            encrypted_data = base58.b58decode(parts[1])
            data_hash = parts[2]
            
            aes_key = self.p_rsa.rsa_decrypt(private_key, encrypted_aes_key)
            decrypted_data = P_AES(aes_key).decrypt(encrypted_data)
            
            if not self.p_hash.verify(decrypted_data, data_hash):
                raise ValueError("Hash verification failed")
            
            return decrypted_data
        except ValueError as e:
            print(f"Decryption error: {e}")
            return None


class P_HASH:
    """Generates and verifies cryptographic hashes"""
    def hash(self, data: str) -> str:
        data_bytes = data.encode("utf-8")
        sha_hash = hashlib.sha3_512(data_bytes).hexdigest()
        processed_hash = self._process_hash("AB" + sha_hash)
        return processed_hash[:32] if len(processed_hash) > 32 else processed_hash.ljust(32, '0')

    def verify(self, data: str, hash: str) -> bool:
        return hmac.compare_digest(self.hash(data), hash)

    def _process_hash(self, combined_hash: str) -> str:
        binary = ''.join(format(ord(c), '08b') for c in combined_hash)
        chunks = [binary[i:i+128] for i in range(0, len(binary), 16)]
        sum_chunks = str(sum(int(chunk, 32) for chunk in chunks) // 10**100)
        
        result = []
        for i in range(0, len(sum_chunks), 2):
            val = int(sum_chunks[i:i+2])
            if 0 <= val <= 25:    result.append(chr(65 + val))
            elif 26 <= val <= 51: result.append(chr(97 + val - 26))
            elif 52 <= val <= 61: result.append(chr(48 + val - 52))
            else:                 result.append(str(val))
        return ''.join(result)


class P_AES:
    """Handles AES-GCM encryption/decryption"""
    def __init__(self, key: bytes):
        self.key = key

    def encrypt(self, data: str) -> bytes:
        nonce = os.urandom(12)
        return nonce + AESGCM(self.key).encrypt(nonce, data.encode(), None)

    def decrypt(self, data: bytes) -> str:
        return AESGCM(self.key).decrypt(data[:12], data[12:], None).decode()


class P_RSA:
    """Handles RSA key generation and operations"""
    @staticmethod
    def generate_keys() -> tuple:
        private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
            backend=default_backend()
        )
        return private_key, private_key.public_key()

    @staticmethod
    def save_key(key, path: str, is_private: bool):
        pem = key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        ) if is_private else key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        )
        with open(path, 'wb') as f:
            f.write(pem)

    @staticmethod
    def load_public_key(pem_data: str):
        return serialization.load_pem_public_key(pem_data.encode(), default_backend())

    @staticmethod
    def load_private_key(pem_data: str):
        return serialization.load_pem_private_key(pem_data.encode(), None, default_backend())

    @staticmethod
    def rsa_encrypt(public_key, message: bytes) -> bytes:
        return public_key.encrypt(message, padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None
        ))

    @staticmethod
    def rsa_decrypt(private_key, ciphertext: bytes) -> bytes:
        return private_key.decrypt(ciphertext, padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None
        ))