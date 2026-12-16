"""A passkey held in software, for the suites that run whole ceremonies.

It answers the API's options with what a browser would send, really signed, so
py_webauthn checks it for real and no test has to say what the library would
have answered. Not `test_`-prefixed, so pytest does not collect it.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from typing import Any

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import bytes_to_base64url

from beats.settings import settings

_PRESENT_AND_VERIFIED = 0x01 | 0x04
_HOLDS_A_NEW_KEY = 0x40


class SoftPasskey:
    """One key pair. `create` answers creation options, `sign` request options."""

    def __init__(self, id_length: int = 32) -> None:
        self._key = ec.generate_private_key(ec.SECP256R1())
        self.raw_id = secrets.token_bytes(id_length)
        self.id = bytes_to_base64url(self.raw_id)

    def _cose(self) -> bytes:
        point = self._key.public_key().public_numbers()
        return cbor2.dumps(
            {1: 2, 3: -7, -1: 1, -2: point.x.to_bytes(32, "big"), -3: point.y.to_bytes(32, "big")}
        )

    def stored_for(self, user_id: str, added: str = "2026-12-01T00:00:00") -> dict[str, Any]:
        """Its row in `credentials`, for a test that starts after the sign-up."""
        return {
            "user_id": user_id,
            "credential_id": self.id,
            "public_key": bytes_to_base64url(self._cose()),
            "sign_count": 0,
            "created_at": added,
        }

    def _client_data(self, kind: str, options: dict[str, Any]) -> bytes:
        return json.dumps(
            {
                "type": kind,
                "challenge": options["challenge"],
                "origin": settings.webauthn_origin,
                "crossOrigin": False,
            }
        ).encode()

    @staticmethod
    def _head(flags: int) -> bytes:
        party = hashlib.sha256(settings.webauthn_rp_id.encode()).digest()
        return party + bytes([flags]) + (0).to_bytes(4, "big")

    def create(self, options: dict[str, Any]) -> dict[str, Any]:
        data = (
            self._head(_PRESENT_AND_VERIFIED | _HOLDS_A_NEW_KEY)
            + bytes(16)
            + len(self.raw_id).to_bytes(2, "big")
            + self.raw_id
            + self._cose()
        )
        return self._answer(
            {
                "clientDataJSON": self._client_data("webauthn.create", options),
                "attestationObject": cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data}),
            }
        )

    def sign(self, options: dict[str, Any]) -> dict[str, Any]:
        client_data = self._client_data("webauthn.get", options)
        data = self._head(_PRESENT_AND_VERIFIED)
        signature = self._key.sign(
            data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256())
        )
        return self._answer(
            {"clientDataJSON": client_data, "authenticatorData": data, "signature": signature}
        )

    def _answer(self, response: dict[str, bytes]) -> dict[str, Any]:
        return {
            "id": self.id,
            "rawId": self.id,
            "type": "public-key",
            "response": {k: bytes_to_base64url(v) for k, v in response.items()},
        }
