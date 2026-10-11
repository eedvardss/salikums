import pytest

from atlas import procurement_market as market


def test_cpv_prefix_is_two_to_five_digits():
    assert market._prefix(" 4523 ") == "4523"
    for bad in ("4", "452331", "45a", ""):
        with pytest.raises(ValueError):
            market._prefix(bad)
