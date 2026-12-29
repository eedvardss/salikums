import pytest
from login import sessions
from login.passwords import Password, with_new_key

OWNER = with_new_key("owner", "unused")
CV = with_new_key("cv", "unused")
BOTH = {"owner": OWNER, "cv": CV}
HOST = "atlas.example.com"
NOW = 1_800_000_000


@pytest.fixture
def token():
    return sessions.new_token(OWNER, HOST, NOW)


def test_a_session_lasts_thirty_days(token):
    last = NOW + 30 * 24 * 3600
    assert sessions.signed_in_as(token, BOTH, HOST, last - 1) == "owner"
    assert sessions.signed_in_as(token, BOTH, HOST, last) is None


def test_every_changed_character_ends_it(token):
    for position, character in enumerate(token):
        other = "1" if character != "1" else "2"
        changed = token[:position] + other + token[position + 1 :]
        assert sessions.signed_in_as(changed, BOTH, HOST, NOW) is None, changed


@pytest.mark.parametrize("token", ["", ".", "..", "owner", "owner..", "owner.².x", "owner.9.é"])
def test_nonsense_is_no_session(token):
    assert sessions.signed_in_as(token, BOTH, HOST, NOW) is None


def test_a_session_cannot_be_moved_to_another_name_or_date(token):
    name, expires, signature = token.split(".")
    assert sessions.signed_in_as(f"cv.{expires}.{signature}", BOTH, HOST, NOW) is None
    assert sessions.signed_in_as(f"{name}.{int(expires) + 9}.{signature}", BOTH, HOST, NOW) is None


def test_it_counts_on_one_host_only(token):
    assert sessions.signed_in_as(token, BOTH, "other.example.com", NOW) is None
    assert sessions.signed_in_as(token, BOTH, HOST.upper(), NOW) == "owner"


def test_changing_or_removing_a_password_ends_only_its_own_sessions(token):
    others = sessions.new_token(CV, HOST, NOW)
    changed = {"owner": with_new_key("owner", "new"), "cv": CV}
    for passwords in (changed, {"cv": CV}):
        assert sessions.signed_in_as(token, passwords, HOST, NOW) is None
        assert sessions.signed_in_as(others, passwords, HOST, NOW) == "cv"


def test_the_cookie_is_limited_to_this_host():
    for cookie in (sessions.set_cookie("x"), sessions.clear_cookie()):
        assert cookie.startswith("__Host-")
        assert all(part in cookie for part in ("Path=/;", "Secure", "HttpOnly", "SameSite=Lax"))
        assert "Domain" not in cookie


def test_the_tokens_are_found_between_odd_cookies():
    name = sessions.COOKIE
    header = f'a="b; c{{}}=1;{name}=tok=en; {name}2=no; \xa0{name}=no; {name}=second'
    assert sessions.tokens_in(header) == ["tok=en", "second"]
    assert sessions.tokens_in("other=1") == []


def test_the_key_is_not_part_of_the_token(token):
    assert isinstance(OWNER, Password)
    assert OWNER.key not in token
