"""Genera las llaves VAPID para Web Push. Uso: python scripts/vapid.py  (pegar la salida en .env)"""
import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

key = ec.generate_private_key(ec.SECP256R1())
b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
private_key_b64 = key.private_numbers().private_value.to_bytes(32, "big")
public_key_b64 = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
print(f"VAPID_PUBLIC_KEY={b64(public_key_b64)}")
print(f"VAPID_PRIVATE_KEY={b64(private_key_b64)}")
