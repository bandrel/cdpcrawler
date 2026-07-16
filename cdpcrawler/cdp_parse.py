"""Pure parsing helpers — no I/O, no globals. Fully unit-testable."""

from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Iterable

from .models import InventoryItem, Neighbor

CDP_REGEX = re.compile(
    r"Device ID:\ *(\S+)(?:[^\r\n]*\r?\n){1,4}"
    r"[\ ]*IP(?:v4)* [aA]ddress:\ (\S+)\r?\n"
    r"Platform: (?:cisco )*(\S+),[\ ]*Capabilities:.*(Switch)"
)

INVENTORY_REGEX = re.compile(r"NAME:\ ?(\S+).*PID:\ ?(\S+).*SN:\ ?(\S+)")
PROMPT_REGEX = re.compile(r"(.*)[#>]")
IPV4_REGEX = re.compile(r"([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)")


def parse_prompt(prompt: str) -> str:
    match = PROMPT_REGEX.search(prompt)
    return match.group(1) if match else prompt


def parse_ip_addresses(text: str) -> list[str]:
    return IPV4_REGEX.findall(text)


def parse_inventory(output: str) -> list[InventoryItem]:
    items: list[InventoryItem] = []
    for block in output.split("\n\n"):
        line = block.replace("\n", "")
        match = INVENTORY_REGEX.search(line)
        if match:
            items.append(InventoryItem("", match.group(2), match.group(3)))
    return items


def parse_cdp_neighbors(outputs: Iterable[str]) -> list[Neighbor]:
    """Extract CDP neighbors from one or more `show cdp neighbor detail` outputs."""
    neighbors: list[Neighbor] = []
    for output in outputs:
        for chunk in output.split("Device ID:"):
            if not chunk:
                continue
            match = CDP_REGEX.search("Device ID:" + chunk)
            if match is None:
                continue
            fqdn = match.group(1)
            hostname = fqdn.split(".")[0]
            neighbors.append(Neighbor(hostname=hostname, ip=match.group(2), model=match.group(3)))
    return neighbors


def validate_host(host: str) -> bool:
    """Return True if ``host`` is a valid IP address or resolvable hostname."""
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    try:
        socket.gethostbyname(host)
        return True
    except (OSError, socket.gaierror):
        return False


def expand_exclusions(specs: Iterable[str]) -> set[str]:
    """Expand comma-separated CIDRs and single IPs into a set of host strings.

    Bad entries are skipped with no exception — one typo shouldn't abort the whole scan.
    """
    excluded: set[str] = set()
    for spec in specs:
        entry = spec.strip()
        if not entry:
            continue
        try:
            net = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            continue
        if net.num_addresses > 1:
            excluded.update(str(h) for h in net.hosts())
        else:
            excluded.add(str(net.network_address))
    return excluded


def parse_hostfile(text: str) -> list[str]:
    """Yield hosts from an input file, skipping blank lines and ``#`` comments."""
    hosts: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line in seen:
            continue
        seen.add(line)
        hosts.append(line)
    return hosts
