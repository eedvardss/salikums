import pytest
from login import limits
from login.limits import Allowance, Limiter, networks_of

HOME, OFFICE = "192.0.2.1", "192.0.2.2"


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def limiter(clock):
    return Limiter(Allowance(100, 1), clock)


@pytest.fixture(autouse=True)
def three_tries(monkeypatch):
    monkeypatch.setattr(limits, "PER_ADDRESS", Allowance(3, 60))


def test_tries_run_out_and_grow_back_one_by_one(limiter, clock):
    assert [limiter.take(HOME) for _ in range(5)] == [0, 0, 0, 60, 60]
    clock.now += 45
    assert limiter.take(HOME) == 15
    clock.now += 15
    assert limiter.take(HOME) == 0
    assert limiter.take(HOME) == 60


def test_others_are_not_held_up(limiter):
    for _ in range(9):
        limiter.take(HOME)
    assert limiter.take(OFFICE) == 0


def test_a_right_password_costs_nothing_but_forgives_nothing(limiter):
    limiter.take(HOME)
    limiter.take(HOME)
    for _ in range(20):
        assert limiter.take(HOME) == 0
        limiter.give_back(HOME)
    assert limiter.take(HOME) == 0
    assert limiter.take(HOME) > 0


def test_guessing_from_many_networks_hits_the_limit_for_everyone(clock):
    limiter = Limiter(Allowance(10, 5), clock)
    results = [limiter.take(f"198.51.100.{i}") for i in range(20)]
    assert results == [0] * 10 + [5] * 10
    clock.now += 5
    assert limiter.take(HOME) == 0


def test_refused_tries_are_not_remembered(clock):
    limiter = Limiter(Allowance(10, 5), clock)
    for i in range(200):
        limiter.take(f"198.51.100.{i}")
    assert len(limiter._networks) == 10
    clock.now += 3600
    limiter.take(HOME)
    assert list(limiter._networks) == [HOME]


def test_one_large_ipv6_network_cannot_use_up_everyones_tries(clock):
    limiter = Limiter(clock=clock)
    refused = 0
    for second in range(3600):
        clock.now += 1
        limiter.take(f"2001:db8:1:{second:x}::1")
        if second % 60 == 0:
            refused += bool(limiter.take(HOME))
            limiter.give_back(HOME)
    assert refused == 0


@pytest.mark.parametrize(
    ("address", "networks"),
    [
        ("192.0.2.7", ["192.0.2.7"]),
        ("::ffff:192.0.2.7", ["192.0.2.7"]),
        ("2001:db8:1:2:aaaa::1", ["2001:db8:1:2::/64", "2001:db8:1::/48"]),
        ("2001:db8:1:2:ffff:ffff:ffff:ffff", ["2001:db8:1:2::/64", "2001:db8:1::/48"]),
        ("2001:db8:1:3::1", ["2001:db8:1:3::/64", "2001:db8:1::/48"]),
    ],
)
def test_the_networks_of_an_address(address, networks):
    assert [network for network, _ in networks_of(address)] == networks
