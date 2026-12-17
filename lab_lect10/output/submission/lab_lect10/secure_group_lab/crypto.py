"""AES-256-GCM; metadata được xác thực, nonce duy nhất trong từng tiến trình."""

import base64
import json
import secrets
import threading

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_prefix = secrets.token_bytes(8)
_counter = 0
_lock = threading.Lock()


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def b64(value):
    return base64.b64encode(value).decode("ascii")


def unb64(value):
    return base64.b64decode(value, validate=True)


def new_key():
    return secrets.token_bytes(32)


def seal(key, payload, meta):
    global _counter
    if len(key) != 32:
        raise ValueError("AES-256 requires a 32-byte key")
    with _lock:
        if _counter >= 2**32:
            raise OverflowError("GCM nonce space exhausted")
        nonce = _prefix + _counter.to_bytes(4, "big")
        _counter += 1
    return {
        "meta": meta,
        "nonce": b64(nonce),
        "ciphertext": b64(
            AESGCM(key).encrypt(nonce, canonical(payload), canonical(meta))
        ),
    }


def open_sealed(key, envelope, expected=None):
    if set(envelope) != {"meta", "nonce", "ciphertext"}:
        raise ValueError("Invalid AES-GCM envelope")
    if expected is not None and envelope["meta"] != expected:
        raise ValueError("Unexpected authenticated context")
    nonce = unb64(envelope["nonce"])
    if len(nonce) != 12:
        raise ValueError("GCM nonce must be 12 bytes")
    return json.loads(
        AESGCM(key).decrypt(
            nonce, unb64(envelope["ciphertext"]), canonical(envelope["meta"])
        )
    )
