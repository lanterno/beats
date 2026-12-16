"""When two addresses are one (docs/account-controls.md § Addresses)."""

import pytest

from beats.domain.addresses import may_be_an_address, normal_form


@pytest.mark.parametrize(
    ("typed", "normal"),
    [
        (" Ana@Example.COM ", "ana@example.com"),
        # Only the domain's own server knows what these mean.
        ("a.na+work@gmail.com", "a.na+work@gmail.com"),
        ("ana@bücher.example", "ana@xn--bcher-kva.example"),
        ("ana@XN--BCHER-KVA.example", "ana@xn--bcher-kva.example"),
        ("ana@example。com", "ana@example.com"),
        # One letter written two ways.
        ("josé@example.com", "josé@example.com"),
        # Names in use that the standard refuses. `ß` is a letter of its own, not `ss`.
        ("ana@\u2615.example", "ana@xn--53h.example"),
        ("ana@faß❤.ws", "ana@xn--fa-hia8550b.ws"),
        ("ana@straße.example", "ana@xn--strae-oqa.example"),
        # No domain that IDNA takes, and no address at all.
        ("ana@my_host.example", "ana@my_host.example"),
        ("ana", "ana"),
        ("", ""),
    ],
)
def test_the_normal_form(typed, normal):
    assert normal_form(typed) == normal
    assert normal_form(normal) == normal


def test_an_invented_address_is_nobodys_however_it_is_spelled():
    assert may_be_an_address("ana@example.com")
    assert not may_be_an_address("ana@sso.invalid")
    assert not may_be_an_address("ana@sso.Ｉnvalid")
