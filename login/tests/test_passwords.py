import pytest
from login import hashes, manage
from login.passwords import find_password, read_passwords, with_new_key, write_passwords

# "test-only-pass", made by `caddy hash-password` with a low cost.
CADDY_HASH = "$2a$05$98gS/fDRuSAykgLeYJADoOW.hjpiK6WxHKzgwMmVpw6EFWSzS/rl."


def entry(name, password):
    return with_new_key(name, hashes.new_hash(password))


@pytest.fixture
def passwords():
    return {"owner": entry("owner", "first secret"), "cv": entry("cv", "second secret")}


def test_a_password_finds_its_name(passwords):
    assert find_password(passwords, "first secret").name == "owner"
    assert find_password(passwords, "second secret").name == "cv"


@pytest.mark.parametrize("given", ["", "First secret", "first secret ", "a\0b", "x" * 201])
def test_a_wrong_password_finds_nothing(passwords, given):
    assert find_password(passwords, given) is None


def test_all_passwords_are_tried_whichever_matches(passwords, monkeypatch):
    tried = []
    monkeypatch.setattr(hashes, "matches", lambda _given, stored: tried.append(stored) or True)
    assert find_password(passwords, "anything").name == "owner"
    assert len(tried) == 2


def test_the_hash_of_the_old_pop_up_still_works():
    try:
        works = hashes._system_crypt("x", CADDY_HASH).startswith(b"$2")
    except (OSError, AttributeError):
        works = False
    if not works:
        pytest.skip("This system's crypt() has no bcrypt; Debian's has.")
    assert hashes.matches("test-only-pass", CADDY_HASH)
    assert not hashes.matches("test-only-pasS", CADDY_HASH)


def test_the_file_survives_a_round_trip(passwords):
    assert read_passwords(write_passwords(passwords)) == passwords


@pytest.mark.parametrize("change", [("owner ", "Owner "), (" scrypt:", " plain:"), ("\n", " x\n")])
def test_a_damaged_file_is_refused(passwords, change):
    with pytest.raises(ValueError, match="damaged"):
        read_passwords(write_passwords(passwords).replace(*change, 1))


def test_a_name_twice_is_refused(passwords):
    with pytest.raises(ValueError, match="repeats"):
        read_passwords(write_passwords(passwords) * 2)


@pytest.fixture
def file(tmp_path, monkeypatch):
    monkeypatch.setattr(manage, "FILE", tmp_path / "site-passwords")
    return tmp_path / "site-passwords"


def answer(monkeypatch, *answers):
    replies = iter(answers)
    monkeypatch.setattr(manage.getpass, "getpass", lambda _question: next(replies))


def test_set_change_and_remove(file, monkeypatch):
    answer(monkeypatch, "owner password", "owner password", "cv password 1", "cv password 1")
    manage.set_password("owner")
    manage.set_password("cv")
    assert file.stat().st_mode & 0o777 == 0o600
    before = read_passwords(file.read_text())
    answer(monkeypatch, "cv password 2", "cv password 2")
    manage.set_password("cv")
    after = read_passwords(file.read_text())
    assert after["owner"] == before["owner"]
    assert after["cv"].key != before["cv"].key
    assert find_password(after, "cv password 1") is None
    manage.remove_password("cv")
    assert list(read_passwords(file.read_text())) == ["owner"]


@pytest.mark.parametrize(
    "answers", [("short",), ("long enough 1", "long enough 2"), ("same one 12",) * 2]
)
def test_a_refused_change_leaves_the_file_alone(file, monkeypatch, answers):
    file.write_text(write_passwords({"owner": entry("owner", "same one 12")}))
    before = file.read_text()
    answer(monkeypatch, *answers)
    with pytest.raises(SystemExit):
        manage.set_password("cv")
    assert file.read_text() == before


def test_the_last_password_stays(file, monkeypatch):
    answer(monkeypatch, "")
    manage.set_password("owner")
    with pytest.raises(SystemExit):
        manage.remove_password("owner")


def test_moving_over_keeps_the_existing_password_once(file, tmp_path, capsys):
    settings = tmp_path / "caddy.env"
    settings.write_text(f"SITE_USER=salikums\nSITE_PASSWORD_HASH={CADDY_HASH}\nSITE_ADDRESS=x\n")
    manage.prepare(settings)
    moved = file.read_text()
    assert read_passwords(moved)["owner"].hash == CADDY_HASH
    manage.prepare(settings)
    assert file.read_text() == moved
    assert "stays the same" in capsys.readouterr().out


def test_a_new_server_gets_a_password_that_is_shown_once(file, tmp_path, capsys):
    manage.prepare(tmp_path / "missing.env")
    shown = capsys.readouterr().out.strip().rsplit(" ", 1)[1]
    assert find_password(read_passwords(file.read_text()), shown).name == "owner"
