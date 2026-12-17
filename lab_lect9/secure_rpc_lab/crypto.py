"""AES-256-CBC + Encrypt-then-MAC; khong giai ma truoc khi MAC hop le."""

import base64
import hashlib
import hmac
import json
import secrets

from cryptography.hazmat.primitives import hashes, padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


class Rejected(ValueError):
    """Ma ly do noi bo; khong gui chi tiet padding/MAC cho peer."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def canonical(value) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError("non-finite JSON number")


def parse_json(data: bytes):
    return json.loads(
        data.decode("utf-8"),
        object_pairs_hook=_unique,
        parse_constant=_invalid_constant,
    )


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def unb64(value: str) -> bytes:
    if not isinstance(value, str):
        raise ValueError("base64 must be text")
    return base64.b64decode(value, validate=True)


def nonce() -> str:
    return secrets.token_hex(16)


def valid_nonce(value) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 32
        and all(c in "0123456789abcdef" for c in value)
    )


def aes_encrypt(key: bytes, iv: bytes, blocks: bytes) -> bytes:
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return encryptor.update(blocks) + encryptor.finalize()


def aes_decrypt(key: bytes, iv: bytes, blocks: bytes) -> bytes:
    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    return decryptor.update(blocks) + decryptor.finalize()


def mac(key: bytes, data: bytes) -> bytes:
    return hmac.digest(key, data, hashlib.sha256)


def _mac_key(key: bytes, meta: dict) -> bytes:
    # Tach khoa MAC theo muc dich, phien va chieu; khoa AES van la K_AB.
    context = {k: meta[k] for k in ("type", "session_id", "direction")}
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"lect09/hmac/v1/" + canonical(context),
    ).derive(key)


def seal(
    key: bytes,
    payload: dict,
    kind: str,
    session_id: str,
    direction: str,
    sequence: int = 0,
    message_nonce: str | None = None,
) -> dict:
    if len(key) != 32:
        raise ValueError("AES-256 key required")
    meta = {
        "version": 1,
        "type": kind,
        "session_id": session_id,
        "direction": direction,
        "sequence": sequence,
        "nonce": message_nonce if message_nonce is not None else nonce(),
    }
    iv = secrets.token_bytes(16)
    padder = padding.PKCS7(128).padder()
    blocks = padder.update(canonical(payload)) + padder.finalize()
    body = {
        "meta": meta,
        "iv": b64(iv),
        "ciphertext": b64(aes_encrypt(key, iv, blocks)),
    }
    return {**body, "hmac": b64(mac(_mac_key(key, meta), canonical(body)))}


def open_envelope(
    key: bytes, envelope: dict, kind: str, direction: str, session_id: str | None = None
) -> dict:
    try:
        if set(envelope) != {"meta", "iv", "ciphertext", "hmac"}:
            raise Rejected("BAD_ENVELOPE")
        meta = envelope["meta"]
        if not isinstance(meta, dict) or set(meta) != {
            "version",
            "type",
            "session_id",
            "direction",
            "sequence",
            "nonce",
        }:
            raise Rejected("BAD_ENVELOPE")
        if not all(
            isinstance(meta[k], str) for k in ("type", "session_id", "direction")
        ):
            raise Rejected("BAD_ENVELOPE")
        body = {k: envelope[k] for k in ("meta", "iv", "ciphertext")}
        supplied = unb64(envelope["hmac"])
        if not hmac.compare_digest(mac(_mac_key(key, meta), canonical(body)), supplied):
            raise Rejected("BAD_MAC")
        if (
            type(meta["version"]) is not int
            or meta["version"] != 1
            or type(meta["sequence"]) is not int
            or meta["sequence"] < 0
            or not valid_nonce(meta["nonce"])
            or meta["type"] != kind
            or meta["direction"] != direction
            or (session_id is not None and meta["session_id"] != session_id)
        ):
            raise Rejected("CONTEXT")
        iv, ciphertext = unb64(envelope["iv"]), unb64(envelope["ciphertext"])
        if len(iv) != 16 or not ciphertext or len(ciphertext) % 16:
            raise Rejected("BAD_CIPHERTEXT")
        blocks = aes_decrypt(key, iv, ciphertext)
        unpadder = padding.PKCS7(128).unpadder()
        payload = parse_json(unpadder.update(blocks) + unpadder.finalize())
        if not isinstance(payload, dict):
            raise Rejected("BAD_PAYLOAD")
        return payload
    except Rejected:
        raise
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        raise Rejected("BAD_ENVELOPE") from exc
