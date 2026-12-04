"""Encrypt portfolio data for a private GitHub repository.

Format: a small JSON envelope, readable by Python and by the browser (WebCrypto).

    {"v": 1, "alg": "RSA-OAEP-256+A256GCM", "z": 1, "ek": ..., "iv": ..., "ct": ...}

* A fresh random AES-256 key encrypts the data (AES-GCM, which also detects
  tampering); "z": 1 means the data was gzipped first.
* That AES key is encrypted with an RSA-4096 public key (RSA-OAEP, SHA-256).

Anyone with the PUBLIC key can encrypt (the web page, your laptop), but only the
PRIVATE key can decrypt. The private key lives in two places only: the private
repo's Actions secret DATA_KEY and your local backup copy.

    python vault.py unpack DATA_DIR PORTFOLIO_HOME --key key.pem    # repo → files
    python vault.py pack PORTFOLIO_HOME DATA_DIR --key key.pem      # files → repo
"""
from __future__ import annotations

import argparse
import base64
import gzip
import json
import os
from pathlib import Path

ALG = "RSA-OAEP-256+A256GCM"
# What goes into the repo. Never: secrets/, dashboard.html, temp files.
INCLUDE = ("config.yaml", "current.json", "history.csv",
           "reports/*.json", "snapshots/*.json", "cache/*.json")


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def new_keypair() -> tuple[bytes, bytes]:
    """(private PEM, public PEM). The public key is SPKI, which WebCrypto imports."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    k = rsa.generate_private_key(public_exponent=65537, key_size=4096)
    priv = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                           serialization.NoEncryption())
    pub = k.public_key().public_bytes(serialization.Encoding.PEM,
                                      serialization.PublicFormat.SubjectPublicKeyInfo)
    return priv, pub


def public_from_private(priv_pem: bytes) -> bytes:
    from cryptography.hazmat.primitives import serialization
    k = serialization.load_pem_private_key(priv_pem, None)
    return k.public_key().public_bytes(serialization.Encoding.PEM,
                                       serialization.PublicFormat.SubjectPublicKeyInfo)


def _oaep():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    return padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def encrypt(pub_pem: bytes, data: bytes) -> bytes:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    pub = serialization.load_pem_public_key(pub_pem)
    key, iv = os.urandom(32), os.urandom(12)
    ct = AESGCM(key).encrypt(iv, gzip.compress(data, mtime=0), None)
    env = {"v": 1, "alg": ALG, "z": 1, "ek": _b64(pub.encrypt(key, _oaep())),
           "iv": _b64(iv), "ct": _b64(ct)}
    return json.dumps(env).encode()


def decrypt(priv_pem: bytes, blob: bytes) -> bytes:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    env = json.loads(blob)
    if env.get("v") != 1 or env.get("alg") != ALG:
        raise ValueError("unknown encryption format")
    priv = serialization.load_pem_private_key(priv_pem, None)
    key = priv.decrypt(base64.b64decode(env["ek"]), _oaep())
    data = AESGCM(key).decrypt(base64.b64decode(env["iv"]), base64.b64decode(env["ct"]), None)
    return gzip.decompress(data) if env.get("z") else data


def _files(home: Path) -> dict[str, Path]:
    out = {}
    for pat in INCLUDE:
        for p in sorted(home.glob(pat)):
            if p.is_file():
                out[p.relative_to(home).as_posix()] = p
    return out


def pack(home: Path, data_dir: Path, priv_pem: bytes) -> list[str]:
    """Encrypt files from PORTFOLIO_HOME into DATA_DIR as <name>.enc. A file is
    re-encrypted only if its content changed, so git history stays small.
    Returns the names written or removed."""
    pub = public_from_private(priv_pem)
    changed = []
    files = _files(home)
    for rel, src in files.items():
        dst = data_dir / (rel + ".enc")
        plain = src.read_bytes()
        if dst.exists():
            try:
                if decrypt(priv_pem, dst.read_bytes()) == plain:
                    continue
            except Exception:
                pass
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(encrypt(pub, plain))
        changed.append(rel)
    if data_dir.exists():
        for enc in data_dir.rglob("*.enc"):
            rel = enc.relative_to(data_dir).as_posix()[:-4]
            if rel not in files:
                enc.unlink()
                changed.append(rel)
    return changed


def unpack(data_dir: Path, home: Path, priv_pem: bytes) -> int:
    home.mkdir(parents=True, exist_ok=True)
    os.chmod(home, 0o700)
    n = 0
    for enc in sorted(data_dir.rglob("*.enc")) if data_dir.exists() else []:
        rel = enc.relative_to(data_dir).as_posix()[:-4]
        dst = home / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(decrypt(priv_pem, enc.read_bytes()))
        os.chmod(dst, 0o600)
        n += 1
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description="Encrypt / decrypt portfolio data")
    ap.add_argument("cmd", choices=["pack", "unpack"])
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--key", type=Path, required=True, help="private key (PEM)")
    a = ap.parse_args(argv)
    key = a.key.read_bytes()
    if a.cmd == "pack":
        print(f"{len(pack(a.src, a.dst, key))} file(s) changed")
    else:
        print(f"{unpack(a.src, a.dst, key)} file(s) decrypted")


if __name__ == "__main__":
    main()
