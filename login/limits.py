"""Slows down guessing: every address has a few tries that grow back, and so do all together."""

import ipaddress
import math
import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class Allowance:
    tries: int
    seconds_per_try: float


# A few typos cost nothing. After that one try a minute, so nobody waits long.
PER_ADDRESS = Allowance(tries=8, seconds_per_try=60)
# Guessing from many addresses at once: at most some 17,000 tries a day.
EVERYONE = Allowance(tries=60, seconds_per_try=5)


class _Bucket:
    def __init__(self, allowance, now):
        self.allowance, self.left, self.updated = allowance, float(allowance.tries), now

    def refill(self, now):
        grown = max(0.0, now - self.updated) / self.allowance.seconds_per_try
        self.left, self.updated = min(self.allowance.tries, self.left + grown), now

    def wait(self):
        return max(0, math.ceil((1 - self.left) * self.allowance.seconds_per_try))

    def give_back(self):
        self.left = min(self.allowance.tries, self.left + 1)


def network_of(address):
    """One visitor's addresses: a single IPv4 address, or a whole /64 of IPv6."""
    ip = ipaddress.ip_address(address)
    mapped = getattr(ip, "ipv4_mapped", None)
    if ip.version == 4 or mapped:
        return str(mapped or ip)
    return str(ipaddress.ip_network((int(ip), 64), strict=False))


class Limiter:
    def __init__(self, per_address=PER_ADDRESS, everyone=EVERYONE, clock=time.monotonic):
        self._per_address, self._clock = per_address, clock
        self._everyone = _Bucket(everyone, clock())
        self._addresses = {}
        self._lock = threading.Lock()

    def take(self, address):
        """Use up one try. Returns 0, or how many seconds to wait when none is left."""
        with self._lock:
            now = self._clock()
            self._forget_quiet_addresses(now)
            self._everyone.refill(now)
            network = network_of(address)
            bucket = self._addresses.get(network) or _Bucket(self._per_address, now)
            wait = max(bucket.wait(), self._everyone.wait())
            if wait:
                return wait
            bucket.left -= 1
            self._everyone.left -= 1
            self._addresses[network] = bucket
            return 0

    def give_back(self, address):
        """The password was right: that try does not count. Earlier wrong ones still do."""
        with self._lock:
            self._everyone.give_back()
            bucket = self._addresses.get(network_of(address))
            if bucket:
                bucket.give_back()

    def _forget_quiet_addresses(self, now):
        """The limit for everyone keeps this list short: new addresses cost a try as well."""
        for bucket in self._addresses.values():
            bucket.refill(now)
        self._addresses = {
            network: bucket
            for network, bucket in self._addresses.items()
            if bucket.left < bucket.allowance.tries
        }
