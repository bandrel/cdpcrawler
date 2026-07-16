from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Neighbor:
    hostname: str
    ip: str
    model: str


@dataclass(frozen=True)
class InventoryItem:
    hostname: str
    pid: str
    serial: str


@dataclass
class ScanConfig:
    username: str
    password: str
    hosts: set[str] = field(default_factory=set)
    excluded: set[str] = field(default_factory=set)
    threads: int = 8
    telnet_enabled: bool = False
    strict_host_keys: bool = False
    verbose: bool = False


@dataclass
class ScanError:
    host: str
    message: str
    protocol: str


DEVICE_TYPES: dict[str, tuple[str, int]] = {
    "SSH": ("cisco_ios", 22),
    "Telnet": ("cisco_ios_telnet", 23),
}

DEFAULT_COMMANDS: tuple[str, ...] = ("show cdp neighbor detail", "show inventory")
