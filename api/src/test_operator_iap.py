"""The IAP verifier of the operator deployment (beats/operator/iap.py)."""

import time

import httpx
import jwt
import jwt.algorithms
import pytest

AUDIENCE = "/projects/123/locations/europe-west1/services/beats-operator"


def _es256_keypair():
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    jwk = jwt.algorithms.ECAlgorithm.to_jwk(key.public_key(), as_dict=True)
    jwk["kid"] = "kid-1"
    return key, jwk


def _verifier(jwk, audience=AUDIENCE):
    from beats.operator.iap import IAPVerifier

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"keys": [jwk]})

    return IAPVerifier(audience, transport=httpx.MockTransport(handler))


def _assertion(key, *, kid="kid-1", alg="ES256", **overrides) -> str:
    now = int(time.time())
    claims = {
        "iss": "https://cloud.google.com/iap",
        "aud": AUDIENCE,
        "sub": "accounts.google.com:111",
        "email": "op@example.test",
        "iat": now,
        "exp": now + 600,
        **overrides,
    }
    return jwt.encode(claims, key, algorithm=alg, headers={"kid": kid})


class TestIAPVerifier:
    """Each check Google's signed-headers guide requires has a test that
    fails it on purpose — the verifier is the whole production wall."""

    async def test_a_good_assertion_yields_its_claims(self):
        key, jwk = _es256_keypair()
        claims = await _verifier(jwk).verify(_assertion(key))
        assert claims["sub"] == "accounts.google.com:111"

    async def test_wrong_audience_is_rejected(self):
        from beats.operator.iap import IAPRejected

        key, jwk = _es256_keypair()
        with pytest.raises(IAPRejected):
            await _verifier(jwk).verify(_assertion(key, aud="/projects/999/other"))

    async def test_wrong_issuer_is_rejected(self):
        from beats.operator.iap import IAPRejected

        key, jwk = _es256_keypair()
        with pytest.raises(IAPRejected):
            await _verifier(jwk).verify(_assertion(key, iss="https://evil.test"))

    async def test_an_expired_assertion_is_rejected(self):
        from beats.operator.iap import IAPRejected

        key, jwk = _es256_keypair()
        now = int(time.time())
        with pytest.raises(IAPRejected):
            await _verifier(jwk).verify(_assertion(key, iat=now - 7200, exp=now - 3600))

    async def test_an_unknown_key_is_rejected(self):
        from beats.operator.iap import IAPRejected

        key, jwk = _es256_keypair()
        with pytest.raises(IAPRejected):
            await _verifier(jwk).verify(_assertion(key, kid="kid-unknown"))

    async def test_a_non_es256_algorithm_is_rejected_before_any_key_is_read(self):
        """`alg` is attacker-controlled; pinning ES256 before key lookup is
        what forecloses algorithm-confusion."""
        from beats.operator.iap import IAPRejected

        _key, jwk = _es256_keypair()
        hs = jwt.encode(
            {"iss": "https://cloud.google.com/iap", "aud": AUDIENCE, "sub": "x"},
            "a-shared-secret-of-at-least-32-bytes!!",
            algorithm="HS256",
            headers={"kid": "kid-1"},
        )
        with pytest.raises(IAPRejected):
            await _verifier(jwk).verify(hs)

    async def test_an_unreachable_key_set_is_unavailable_not_rejected(self):
        """Nothing is known about the caller either way — a 503, never a
        401 that reads as 'you are not allowed'."""
        from beats.operator.iap import IAPUnavailable, IAPVerifier

        key, _ = _es256_keypair()

        def down(request: httpx.Request) -> httpx.Response:
            return httpx.Response(502)

        verifier = IAPVerifier(AUDIENCE, transport=httpx.MockTransport(down))
        with pytest.raises(IAPUnavailable):
            await verifier.verify(_assertion(key))
