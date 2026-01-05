# test.py
import os
import subprocess
import tempfile
import core
from core import CryptoHandler, RSAOperations
from cryptography.hazmat.primitives import serialization

# -------------------------------
# Step 1: Generate RSA keys using core directly
# -------------------------------
print("[*] Generating RSA keys (core)...")
private_key, public_key = RSAOperations.generate_keys()
priv_pem = private_key.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.PKCS8,
    encryption_algorithm=serialization.NoEncryption()
).decode()
pub_pem = public_key.public_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PublicFormat.SubjectPublicKeyInfo
).decode()

# -------------------------------
# Step 2: Prepare test message
# -------------------------------
message = "سلام دنیا! این یک تست است. 12345 🛠️"
print(f"[*] Original message: {message}")

# -------------------------------
# Step 3: Encrypt using core
# -------------------------------
payload = CryptoHandler.full_encrypt(pub_pem, message, encode="base64")
preview = CryptoHandler.preview_text(payload)
print("[*] Encrypted preview (core):")
print(preview[:200], "...")  # just show start

# -------------------------------
# Step 4: Decrypt using core
# -------------------------------
decrypted = CryptoHandler.full_decrypt(priv_pem, payload)
print(f"[*] Decrypted message (core): {decrypted}")
assert decrypted == message, "Core decrypt failed!"
print("[+] Core encryption/decryption successful!")

# -------------------------------
# Step 5: Test CLI commands in temp files
# -------------------------------
with tempfile.TemporaryDirectory() as tmp:
    priv_file = os.path.join(tmp, "private.pem")
    pub_file = os.path.join(tmp, "public.pem")
    payload_file = os.path.join(tmp, "payload.bin")
    decrypted_file = os.path.join(tmp, "decrypted.txt")

    # Save keys
    with open(priv_file, "w", encoding="utf-8") as f:
        f.write(priv_pem)
    with open(pub_file, "w", encoding="utf-8") as f:
        f.write(pub_pem)

    print("[*] Testing CLI encryption...")
    # Encrypt
    subprocess.run([
        "python", "cli.py", "encrypt",
        "--public", pub_file,
        "--message", message,
        "--output", payload_file,
        "--encode", "base64"
    ], check=True)

    print("[*] Testing CLI decryption...")
    # Decrypt
    subprocess.run([
        "python", "cli.py", "decrypt",
        "--private", priv_file,
        "--input", payload_file,
        "--output", decrypted_file
    ], check=True)

    # Read decrypted content
    with open(decrypted_file, "r", encoding="utf-8") as f:
        decrypted_cli = f.read()

    print(f"[*] Decrypted message (CLI): {decrypted_cli}")
    assert decrypted_cli == message, "CLI decrypt failed!"
    print("[+] CLI encryption/decryption successful!")
