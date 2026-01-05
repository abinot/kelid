# cli_rsa.py
import os
import sys
import argparse
from core import RSAOperations, CryptoHandler, encode_base85, decode_base85

def generate_keys(args):
    private_key, public_key = RSAOperations.generate_keys()
    priv_path = args.private if args.private else "private_key.pem"
    pub_path = args.public if args.public else "public_key.pem"
    RSAOperations.save_key(private_key, priv_path, is_private=True)
    RSAOperations.save_key(public_key, pub_path, is_private=False)
    print(f"[+] Keys generated:")
    print(f"  Private key -> {priv_path}")
    print(f"  Public key  -> {pub_path}")

def encrypt_message(args):
    # load public key
    with open(args.public, "r") as f:
        pub = f.read()
    # load message
    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            msg = f.read()
    else:
        msg = args.message
    payload = CryptoHandler.full_encrypt(pub, msg, encode=args.encode)
    # save
    if args.output:
        with open(args.output, "wb") as f:
            f.write(payload)
        print(f"[+] Encrypted payload saved to {args.output}")
    else:
        print("[+] Encrypted payload preview:")
        print(CryptoHandler.preview_text(payload))

def decrypt_message(args):
    # load private key
    with open(args.private, "r") as f:
        priv = f.read()
    # load payload
    payload_bytes = None
    if args.input:
        with open(args.input, "rb") as f:
            payload_bytes = f.read()
    elif args.payload:
        payload_bytes = args.payload.encode("utf-8")
    else:
        print("[-] Either --input or --payload must be provided")
        return

    try:
        plain = CryptoHandler.full_decrypt(priv, payload_bytes)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(plain)
            print(f"[+] Decrypted message saved to {args.output}")
        else:
            print("[+] Decrypted message:")
            print(plain)
    except Exception as e:
        print(f"[-] Decryption failed: {e}")

def main():
    parser = argparse.ArgumentParser(description="RSA Hybrid Encrypt/Decrypt CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    # generate keys
    gk = sub.add_parser("genkeys", help="Generate RSA key pair")
    gk.add_argument("--private", "-p", help="Private key file path")
    gk.add_argument("--public", "-u", help="Public key file path")
    gk.set_defaults(func=generate_keys)

    # encrypt
    enc = sub.add_parser("encrypt", help="Encrypt a message")
    enc.add_argument("--public", "-u", required=True, help="Friend's public key file")
    enc.add_argument("--message", "-m", help="Message text to encrypt")
    enc.add_argument("--input", "-i", help="File path to read message from")
    enc.add_argument("--output", "-o", help="Output payload file path")
    enc.add_argument("--encode", "-e", default="base64",
                     choices=["base64", "none", "base58", "base62", "base85"],
                     help="Encoding for the encrypted body")
    enc.set_defaults(func=encrypt_message)

    # decrypt
    dec = sub.add_parser("decrypt", help="Decrypt a payload")
    dec.add_argument("--private", "-p", required=True, help="Your private key file")
    dec.add_argument("--input", "-i", help="Encrypted payload file")
    dec.add_argument("--payload", "-m", help="Encrypted payload as string")
    dec.add_argument("--output", "-o", help="Output decrypted message file")
    dec.set_defaults(func=decrypt_message)

    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
