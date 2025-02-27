from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes, serialization
import os
import hashlib
from typing import Optional

class P_ENCRYPTION:
    """
    A class to verify data integrity using hash and AES encryption.
    """
    def __init__(self, data: str, key_global: bytes):
        self.data = data
        self.key_global = key_global
        p_hash = P_HASH()
        hash = p_hash.hash(data)  # Hash the data
        if p_hash.verify(data, hash):  # Verify hash
            if P_AES(key_global).verify(data, key_global):  # Verify AES
                self.result = True  # Both hash and AES are verified
            else:
                self.result = False  # AES not verified, but hash is
        else:
            self.result = False  # Neither hash nor AES verified

    def __str__(self):
        return str(self.result)  # Allow printing the result


class P_HASH:
    """
    A class to handle hashing operations using SHA3-512 and MD5.
    """
    def hash(self, data: str) -> str:
        """
        Generate a combined hash using SHA3-512 and MD5.
        """
        data = data.encode()
        sha3_512_hashed_data = hashlib.sha3_512(data).hexdigest()
        md5_hashed_data = hashlib.md5(data).hexdigest()
        combined_hash = sha3_512_hashed_data + md5_hashed_data

        # Convert to binary and process
        binary_representation = ''.join(format(ord(i), '08b') for i in combined_hash)
        chunks_of_seven = [binary_representation[i:i+128] for i in range(0, len(binary_representation), 16)]
        sum_of_chunks = sum(int(chunk, 32) for chunk in chunks_of_seven)
        sum_of_chunks = str(sum_of_chunks // (pow(10, 100)))

        # Map to alphanumeric characters
        result_string = ''
        for i in range(0, len(sum_of_chunks), 2):
            part = sum_of_chunks[i:i+2]
            value = int(part)
            if 0 <= value <= 25:
                result_string += chr(65 + value)  # 'A'-'Z'
            elif 26 <= value <= 51:
                result_string += chr(97 + (value - 26))  # 'a'-'z'
            elif 52 <= value <= 61:
                result_string += chr(48 + (value - 52))  # '0'-'9'
            else:
                result_string += str(value)  # Other values
        return result_string

    def verify(self, data: str, hash: str) -> bool:
        """
        Verify if the hash matches the data.
        """
        return self.hash(data) == hash


class P_AES:
    """
    A class to handle AES encryption and decryption.
    """
    def __init__(self, key: bytes):
        self.key = key

    @staticmethod
    def pad(data: bytes, block_size: int) -> bytes:
        """
        Pad data to match block size.
        """
        padding_length = block_size - (len(data) % block_size)
        return data + bytes([padding_length] * padding_length)

    @staticmethod
    def unpad(data: bytes) -> bytes:
        """
        Remove padding from data.
        """
        padding_length = data[-1]
        return data[:-padding_length]

    def encrypt(self, data: str) -> bytes:
        """
        Encrypt data using AES-CBC.
        """
        iv = os.urandom(16)
        cipher = Cipher(algorithms.AES(self.key), modes.CBC(iv), backend=default_backend())
        encryptor = cipher.encryptor()
        padded_data = self.pad(data.encode(), algorithms.AES.block_size)
        encrypted_text = encryptor.update(padded_data) + encryptor.finalize()
        return iv + encrypted_text

    def decrypt(self, data: bytes) -> str:
        """
        Decrypt data using AES-CBC.
        """
        iv = data[:16]
        data = data[16:]
        cipher = Cipher(algorithms.AES(self.key), modes.CBC(iv), backend=default_backend())
        decryptor = cipher.decryptor()
        decrypted_data = decryptor.update(data) + decryptor.finalize()
        return self.unpad(decrypted_data).decode()

    def verify(self, data: str, key: bytes) -> bool:
        """
        Verify AES encryption by encrypting and decrypting.
        """
        p_aes = P_AES(key)
        encrypted = p_aes.encrypt(data)
        decrypted = p_aes.decrypt(encrypted)
        return decrypted == data


class P_RSA:
    """
    A class to handle RSA encryption, decryption, and key management.
    """
    @staticmethod
    def generate_keys() -> tuple:
        """
        Generate RSA private and public keys.
        """
        private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
            backend=default_backend()
        )
        public_key = private_key.public_key()
        return private_key, public_key

    @staticmethod
    def save_key(key, path: str, is_private: bool) -> None:
        """
        Save RSA key to a file.
        """
        if is_private:
            key_bytes = key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption()
            )
        else:
            key_bytes = key.public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo
            )
        with open(path, 'wb') as f:
            f.write(key_bytes)

    @staticmethod
    def load_public_key(pem_data: str):
        """
        Load RSA public key from PEM data.
        """
        return serialization.load_pem_public_key(
            pem_data.encode(),
            backend=default_backend()
        )

    @staticmethod
    def load_private_key(pem_data: str):
        """
        Load RSA private key from PEM data.
        """
        return serialization.load_pem_private_key(
            pem_data.encode(),
            password=None,
            backend=default_backend()
        )

    @staticmethod
    def rsa_encrypt(public_key, message: str) -> bytes:
        """
        Encrypt a message using RSA-OAEP.
        """
        return public_key.encrypt(
            message.encode(),
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )

    @staticmethod
    def rsa_decrypt(private_key, ciphertext: bytes) -> str:
        """
        Decrypt a message using RSA-OAEP.
        """
        return private_key.decrypt(
            ciphertext,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        ).decode()
    





# Example for P_HASH
p_hash = P_HASH()
data = "Hello, World!"
hashed_data = p_hash.hash(data)
print(f"Hashed Data: {hashed_data}")
print(f"Verify Hash: {p_hash.verify(data, hashed_data)}")

# Example for P_AES
key = os.urandom(32)  # 256-bit key
p_aes = P_AES(key)
encrypted = p_aes.encrypt(data)
print(f"Encrypted Data: {encrypted.hex()}")
decrypted = p_aes.decrypt(encrypted)
print(f"Decrypted Data: {decrypted}")
print(f"Verify AES: {p_aes.verify(data, key)}")

# Example for P_RSA
private_key, public_key = P_RSA.generate_keys()
P_RSA.save_key(private_key, "private.pem", is_private=True)
P_RSA.save_key(public_key, "public.pem", is_private=False)

loaded_public_key = P_RSA.load_public_key(open("public.pem").read())
loaded_private_key = P_RSA.load_private_key(open("private.pem").read())

encrypted_rsa = P_RSA.rsa_encrypt(loaded_public_key, data)
print(f"RSA Encrypted: {encrypted_rsa.hex()}")
decrypted_rsa = P_RSA.rsa_decrypt(loaded_private_key, encrypted_rsa)
print(f"RSA Decrypted: {decrypted_rsa}")

# Example for P_ENCRYPTION
p_encryption = P_ENCRYPTION(data, key)
print(f"P_ENCRYPTION Result: {p_encryption}")