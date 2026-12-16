"""When two addresses are one (docs/account-controls.md § Addresses)."""

import pytest

from beats.domain.addresses import may_be_an_address, may_be_mailed, normal_form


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


@pytest.mark.parametrize(
    ("address", "mailable"),
    [
        ("Ana.B+work@Example.com", True),
        ("o'brien_1@bücher.example", True),
        # Two people, or somebody else, to a mail server.
        ("ana,eve@example.com", False),
        ("ana;eve@example.com", False),
        ("ana(eve)@example.com", False),
        ("<ana@example.com>", False),
        ('"ana"@example.com', False),
        ("ana\x00@example.com", False),
        ("ana\u202e@example.com", False),
        # Nothing here sends to a letter outside ASCII before the `@`.
        ("josé@example.com", False),
        ("ana..b@example.com", False),
        (".ana@example.com", False),
        ("ana@-x.example.com", False),
        ("ana@my_host.example", False),
        ("ana@sso.invalid", False),
        (f"{'a' * 65}@example.com", False),
    ],
)
def test_what_a_mail_can_be_sent_to(address, mailable):
    assert may_be_mailed(address) is mailable
