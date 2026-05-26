"""Mercari API 用 DPoP トークン生成（非公式・Mercari フロント互換）。"""
from __future__ import annotations

import base64
import json
import uuid
from time import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils


def _int_to_bytes(n: int) -> bytes:
    return n.to_bytes((n.bit_length() + 7) // 8, byteorder="big")


def _int_to_base64url(n: int) -> str:
    return _bytes_to_base64url(_int_to_bytes(n))


def _str_to_base64url(s: str) -> str:
    return _bytes_to_base64url(s.encode("utf-8"))


def _bytes_to_base64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("utf-8").rstrip("=")


def _public_key_to_jwk(public_key: ec.EllipticCurvePublicKey) -> dict[str, str]:
    numbers = public_key.public_numbers()
    return {
        "crv": "P-256",
        "kty": "EC",
        "x": _int_to_base64url(numbers.x),
        "y": _int_to_base64url(numbers.y),
    }


def generate_dpop(*, method: str, url: str, jti: str | None = None) -> str:
    """Mercari entities:search 等向け DPoP JWT。"""
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()

    payload = {
        "iat": int(time()),
        "jti": jti or str(uuid.uuid4()),
        "htu": url,
        "htm": method.upper(),
    }
    header = {
        "typ": "dpop+jwt",
        "alg": "ES256",
        "jwk": _public_key_to_jwk(public_key),
    }

    header_b64 = _str_to_base64url(json.dumps(header, separators=(",", ":")))
    payload_b64 = _str_to_base64url(json.dumps(payload, separators=(",", ":")))
    data_to_sign = f"{header_b64}.{payload_b64}"

    signature = private_key.sign(data_to_sign.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    r, s = utils.decode_dss_signature(signature)
    sig_b64 = _bytes_to_base64url(_int_to_bytes(r) + _int_to_bytes(s))
    return f"{data_to_sign}.{sig_b64}"
