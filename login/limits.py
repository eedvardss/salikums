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
# An IPv6 customer can own 65,536 networks. This keeps one of them from using up everyone's tries.
PER_LARGE_NETWORK = Allowance(tries=20, seconds_per_try=20)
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


def networks_of(address):
    """Where a visitor comes from: one IPv4 address, or the /64 of an IPv6 one and the /48 around it."""
    ip = ipaddress.ip_address(address)
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if ip.version == 4:
        return [(str(ip), PER_ADDRESS)]
    sizes = ((64, PER_ADDRESS), (48, PER_LARGE_NETWORK))
    return [(str(ipaddress.ip_network((int(ip), n), strict=False)), limit) for n, limit in sizes]


class Limiter:
    def __init__(self, everyone=EVERYONE, clock=time.monotonic):
        self._clock = clock
        self._everyone = _Bucket(everyone, clock())
        self._networks = {}
        self._lock = threading.Lock()

    def take(self, address):
        """Use up one try. Returns 0, or how many seconds to wait when none is left."""
        with self._lock:
            now = self._clock()
            self._forget_quiet_networks(now)
            self._everyone.refill(now)
            buckets = {
                network: self._networks.get(network) or _Bucket(allowance, now)
                for network, allowance in networks_of(address)
            }
            counted = [*buckets.values(), self._everyone]
            wait = max(bucket.wait() for bucket in counted)
            if not wait:
                for bucket in counted:
                    bucket.left -= 1
                self._networks |= buckets
            return wait

    def give_back(self, address):
        """The password was right: that try does not count. Earlier wrong ones still do."""
        with self._lock:
            self._everyone.give_back()
            for network, _ in networks_of(address):
                if network in self._networks:
                    self._networks[network].give_back()

    def _forget_quiet_networks(self, now):
        """The limit for everyone keeps this list short: new networks cost a try as well."""
        for bucket in self._networks.values():
            bucket.refill(now)
        self._networks = {
            network: bucket
            for network, bucket in self._networks.items()
            if bucket.left < bucket.allowance.tries
        }
