"""Encrypting the little that has to be read back, under keys of its own.

AES-GCM with a random nonce. Each text is bound to what it is for, so that one put
in another's place doesn't open. The first key encrypts and all of them decrypt, so
a key is replaced by putting the new one in front.
"""

import base64
import secrets
from collections.abc import Sequence

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_NONCE = 12


class Unreadable(Exception):
    """Not under any of these keys, or not for this."""


class Sealer:
    def __init__(self, keys: Sequence[bytes]) -> None:
        self._keys = [AESGCM(key) for key in keys]

    @property
    def has_key(self) -> bool:
        return bool(self._keys)

    def seal(self, text: str, purpose: str) -> str:
        nonce = secrets.token_bytes(_NONCE)
        sealed = self._keys[0].encrypt(nonce, text.encode(), purpose.encode())
        return base64.urlsafe_b64encode(nonce + sealed).decode()

    def open(self, sealed: str, purpose: str) -> str:
        try:
            whole = base64.b64decode(sealed, altchars=b"-_", validate=True)
        except ValueError as e:
            raise Unreadable from e
        for key in self._keys:
            try:
                return key.decrypt(whole[:_NONCE], whole[_NONCE:], purpose.encode()).decode()
            except InvalidTag, ValueError:
                # ValueError is a text too short to hold a nonce.
                continue
        raise Unreadable
