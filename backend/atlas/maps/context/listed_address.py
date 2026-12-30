"""Tie an address as Rīgas Siltums writes it to the one register building it can mean.

The list shortens first names ("A.Parauga iela"), drops the space in "16. līnija", puts one
before a house letter ("78 A") and calls the outer part of Brīvības gatve "Brīvības iela".
Each rule only rewrites the address; the result counts only when that exact building exists in
the address register. An address that could mean two streets, or none, is left out, never guessed.
"""

import re
from collections import Counter, defaultdict

from .building_identity import building_key

_STREET_AND_HOUSE = re.compile(r"(?P<street>.+?) (?P<house>\d[^ ]*(?: k-\d+)?)$")
_INITIAL = re.compile(r"(?P<initial>[^\W\d_]{1,2})\. ?(?P<rest>[^\W\d_].*)")
# One road under two names: the register numbers Brīvības iela to 200 and Brīvības gatve from 193.
_CONTINUED_AS = {"brīvības iela": "brīvības gatve"}


def _house_number(house):
    return int(re.match(r"\d+", house)[0])


class RegisterStreets:
    """The streets of the register's building keys, findable by a shortened first name."""

    def __init__(self, building_keys):
        """``building_keys`` has one key per register address, so a repeated key is ambiguous."""
        uses = Counter(building_keys)
        self.keys = frozenset(key for key, count in uses.items() if count == 1)
        self.last_number = defaultdict(int)
        self.by_surname = defaultdict(set)
        for key in uses:
            match = _STREET_AND_HOUSE.fullmatch(key)
            if not match:
                continue
            street = match["street"]
            self.last_number[street] = max(self.last_number[street], _house_number(match["house"]))
            first_name, _, rest = street.partition(" ")
            self.by_surname[rest].add(first_name)

    def _full_name(self, street):
        """'a.parauga iela' -> 'anna parauga iela' when only one street fits, else None."""
        short = _INITIAL.fullmatch(street)
        if not short:
            return street
        names = [n for n in self.by_surname[short["rest"]] if n.startswith(short["initial"])]
        return f"{names[0]} {short['rest']}" if len(names) == 1 else None

    def _continued(self, street, house):
        """The road's other name, only past the last number the listed name has."""
        other = _CONTINUED_AS.get(street)
        return other if other and _house_number(house) > self.last_number[street] else None

    def find(self, address):
        """The register building key for a listed address, or None when it is not certain."""
        spaced = re.sub(r"(\d\.)(?=[^\W\d_])", r"\1 ", address)
        joined = re.sub(r"(\d) ([A-Z])(?= k-\d+$|$)", r"\1\2", spaced)
        key = building_key(joined)
        if key is None or key in self.keys:
            return key
        match = _STREET_AND_HOUSE.fullmatch(key)
        if not match:
            return None
        street, house = self._full_name(match["street"]), match["house"]
        if street is None:
            return None
        found = f"{self._continued(street, house) or street} {house}"
        return found if found in self.keys else None
