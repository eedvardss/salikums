import pytest
from login.limits import Allowance, Limiter, network_of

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
    return Limiter(Allowance(3, 60), Allowance(100, 1), clock)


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


def test_guessing_from_many_addresses_hits_the_limit_for_everyone(clock):
    limiter = Limiter(Allowance(3, 60), Allowance(10, 5), clock)
    results = [limiter.take(f"198.51.100.{i}") for i in range(20)]
    assert results == [0] * 10 + [5] * 10
    clock.now += 5
    assert limiter.take(HOME) == 0


def test_refused_tries_are_not_remembered_as_addresses(clock):
    limiter = Limiter(Allowance(3, 60), Allowance(10, 5), clock)
    for i in range(200):
        limiter.take(f"198.51.100.{i}")
    assert len(limiter._addresses) == 10
    clock.now += 3600
    limiter.take(HOME)
    assert list(limiter._addresses) == [HOME]


@pytest.mark.parametrize(
    ("address", "network"),
    [
        ("192.0.2.7", "192.0.2.7"),
        ("::ffff:192.0.2.7", "192.0.2.7"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:ffff:ffff:ffff:ffff", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
    ],
)
def test_one_visitor_is_one_network(address, network):
    assert network_of(address) == network
