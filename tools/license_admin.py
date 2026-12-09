"""Seller-only CLI. Do not distribute private keys or this administration workflow."""
import argparse
import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from licensing import PRODUCT, canonical


def external_private(path):
    path = Path(path).resolve()
    if path.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Özel anahtarı proje/depo dışında saklayın.")
    return path


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("init-keys")
    generate.add_argument("--private", required=True)
    generate.add_argument("--public", required=True)
    issue = commands.add_parser("issue")
    issue.add_argument("--private", required=True)
    issue.add_argument("--customer", required=True)
    issue.add_argument("--major", type=int, default=1)
    issue.add_argument("--output", required=True)
    args = parser.parse_args()
    private = external_private(args.private)
    if args.command == "init-keys":
        public = Path(args.public)
        if private.exists() or public.exists():
            raise FileExistsError("Mevcut anahtarların üzerine yazılmaz.")
        key = Ed25519PrivateKey.generate()
        with private.open("xb") as stream:
            stream.write(key.private_bytes(serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        with public.open("xb") as stream:
            stream.write(key.public_key().public_bytes(serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo))
        print("Anahtarlar oluşturuldu. Özel anahtarı güvenli ve çevrimdışı tutun.")
    else:
        if not 1 <= len(args.customer.strip()) <= 200 or args.major < 1:
            raise ValueError("Müşteri ve ana sürüm geçerli olmalıdır.")
        key = serialization.load_pem_private_key(private.read_bytes(), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError("Ed25519 anahtarı gerekir.")
        payload = {"schema":1, "product":PRODUCT, "kind":"perpetual",
            "license_id":str(uuid.uuid4()), "customer":args.customer.strip(),
            "max_major":args.major, "issued_at":datetime.now(timezone.utc).isoformat()}
        token = {"payload":payload, "signature":base64.b64encode(key.sign(canonical(payload))).decode("ascii")}
        with Path(args.output).open("x", encoding="utf-8") as stream:
            json.dump(token, stream, ensure_ascii=False, indent=2)
        print("İmzalı lisans dosyası oluşturuldu.")


if __name__ == "__main__":
    main()
