import base64
import os
import requests
import hashlib
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding as sym_padding
from cryptography.hazmat.backends import default_backend


core = "1.0.0" #version
token = 1234567890 # must get from ...
enc_key = "Abinot" 
user_id = 1234567890 # must get from ...
user_agent = "AbinotPhoenix/" + core + "(AbinotOS " + core + ";)"
request_header = user_agent

# AES Configuration
AES_KEY = hashlib.sha256(enc_key.encode('utf-8')).digest()  # For demonstration only - insecure in production!

class CryptoUtils:
    @staticmethod
    def aes_encrypt(data: bytes) -> bytes:
        iv = os.urandom(16)
        cipher = Cipher(algorithms.AES(AES_KEY), modes.CBC(iv), backend=default_backend())
        encryptor = cipher.encryptor()
        padder = sym_padding.PKCS7(128).padder()
        padded_data = padder.update(data) + padder.finalize()
        encrypted = encryptor.update(padded_data) + encryptor.finalize()
        return iv + encrypted

    @staticmethod
    def aes_decrypt(data: bytes) -> bytes:
        iv = data[:16]
        ciphertext = data[16:]
        cipher = Cipher(algorithms.AES(AES_KEY), modes.CBC(iv), backend=default_backend())
        decryptor = cipher.decryptor()
        decrypted = decryptor.update(ciphertext) + decryptor.finalize()
        unpadder = sym_padding.PKCS7(128).unpadder()
        return unpadder.update(decrypted) + unpadder.finalize()

class RSAOperations:
    @staticmethod
    def generate_keys():
        private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
            backend=default_backend()
        )
        public_key = private_key.public_key()
        return private_key, public_key

    @staticmethod
    def save_key(key, path: str, is_private: bool): # we have to save it safe. in this code save in directory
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
    def load_public_key(pem_data: str): #we have load from text input and server( find user online or convert user name to public key)
        return serialization.load_pem_public_key(
            pem_data.encode(),
            backend=default_backend()
        )

    @staticmethod
    def load_private_key(pem_data: str): #we have load from private and secure place . (store safe and secure)
        return serialization.load_pem_private_key(
            pem_data.encode(),
            password=None,
            backend=default_backend()
        )

    @staticmethod
    def rsa_encrypt(public_key, message: str) -> bytes:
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
        return private_key.decrypt(
            ciphertext,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        ).decode()

class CryptoHandler:
    @staticmethod
    def full_encrypt(public_key_pem: str, message: str) -> str:
        public_key = RSAOperations.load_public_key(public_key_pem)
        rsa_cipher = RSAOperations.rsa_encrypt(public_key, message)
        aes_cipher = CryptoUtils.aes_encrypt(rsa_cipher)
        return base64.b64encode(aes_cipher).decode()

    @staticmethod
    def full_decrypt(private_key_pem: str, ciphertext: str) -> str:
        aes_cipher = base64.b64decode(ciphertext)
        rsa_cipher = CryptoUtils.aes_decrypt(aes_cipher)
        private_key = RSAOperations.load_private_key(private_key_pem)
        return RSAOperations.rsa_decrypt(private_key, rsa_cipher)







# generate token
# number of public key + number of private key  = x
# x * (number of hash of build number) or (number of hash of any static data of hardware of computer) = y
# get avrage between x and y = z
# z / number of hash of url of hostname or ip of server without dot(.)
# z (conert float to int)
# z have to be 15 digit (15 digit from start of string. if its lower than 15 we have to (z*10) or ... ) 
# split like "1,1,2,2,3,3,1,1"
# for example "1234567890" => "AA34FI90"
# A <= 10, B <= 20 , C <= 30 , .. 
 
def generate_token(user_id: str, plaintext: str = None) -> str:
    plaintext = plaintext or user_id
    
    """
    Encrypts a private_key and public_key with AES-256-CBC and returns SHA512 hash of the encrypted text
    
    Args:
        plaintext: Input string to be processed
        
    Returns:
        SHA512 hex digest of the AES-encrypted text
    """
    # Generate random encryption key and IV
    key = os.urandom(32)  # AES-256 key (32 bytes)
    iv = os.urandom(16)   # 128-bit IV

    # Create AES-CBC cipher
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    encryptor = cipher.encryptor()

    # Pad the plaintext
    padder = padding.PKCS7(128).padder()
    padded_data = padder.update(plaintext.encode('utf-8')) + padder.finalize()

    # Encrypt the data
    ciphertext = encryptor.update(padded_data) + encryptor.finalize()

    # Calculate SHA512 hash of the encrypted data
    sha512_hash = hashlib.sha512(ciphertext).hexdigest()
    
    return sha512_hash


def get_public_key(user_id: str = user_id, url: str = 'http://a.abinot.ir/phoenix/api/get_public_key/', 
                  encoding: str = 'utf-8', headers: dict = request_header) -> requests.Response:
    """
    Get public key from API by sending hashed user ID
    
    Args:
        user_id (str): User ID to process
        url (str): API endpoint URL
        encoding (str): Encoding for hash conversion
        headers (dict): Optional request headers
        
    Returns:
        requests.Response: Response object from the API
    """
    try:
        # Calculate hashes
        sha256_hash = hashlib.sha256(user_id.encode(encoding)).hexdigest()
        md5_hash = hashlib.md5(user_id.encode(encoding)).hexdigest()
        
        # Prepare request data
        data = {
            'user_id': user_id,
            'w_user_id_sha256': sha256_hash,
            'w_user_id_md5': md5_hash
        }
        
        # Set default headers if none provided
        if headers is None:
            headers = {
                'User-Agent': request_header,
                'Accept': 'application/json',
                "Connection": "keep-alive"
            }
        
        # Make POST request
        response = requests.post(url, data=data, headers=headers)
        return response
        
    except requests.exceptions.RequestException as e:
        print(f"Request failed: {str(e)}")
        return None