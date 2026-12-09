"""Explicit LAN access: allow only the selected private IPv4 address as a Host."""
import ipaddress
import os
import socket

PRIVATE_NETWORKS = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]"}


def private_address(value):
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        raise ValueError("Use your computer's private IPv4 address, for example 192.168.1.20.") from None
    if address.version != 4 or not any(address in network for network in PRIVATE_NETWORKS):
        raise ValueError("LAN access needs a private IPv4 address in 10.x.x.x, 172.16–31.x.x or 192.168.x.x.")
    return str(address)


def lan_address():
    """Prefer the default route's interface; connecting a UDP socket sends no packets."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            return private_address(probe.getsockname()[0])
    except (OSError, ValueError):
        pass
    try:
        candidates = {private_address(item[4][0]) for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
                      if any(ipaddress.ip_address(item[4][0]) in network for network in PRIVATE_NETWORKS)}
        if len(candidates) == 1:
            return candidates.pop()
    except (OSError, ValueError):
        pass
    raise ValueError("Couldn't identify one Wi-Fi/LAN address. Run ipconfig and use: python run.py --lan YOUR_IPV4_ADDRESS")


def allowed_hosts():
    hosts = set(LOCAL_HOSTS)
    selected = os.environ.get("FRAGNADE_LAN_HOST")
    if selected:
        hosts.add(private_address(selected))
    return hosts
