from __future__ import annotations

import logging
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from threading import Condition, Lock
from typing import Any

from netmiko import ConnectHandler
from netmiko.exceptions import (
    NetmikoAuthenticationException,
    NetmikoTimeoutException,
)

from .cdp_parse import (
    parse_cdp_neighbors,
    parse_inventory,
    parse_ip_addresses,
    parse_prompt,
)
from .models import (
    DEFAULT_COMMANDS,
    DEVICE_TYPES,
    InventoryItem,
    Neighbor,
    ScanConfig,
    ScanError,
)

log = logging.getLogger(__name__)


def _build_device(host: str, config: ScanConfig, mode: str) -> dict[str, Any]:
    device_type, port = DEVICE_TYPES[mode]
    device: dict[str, Any] = {
        "device_type": device_type,
        "ip": host,
        "username": config.username,
        "password": config.password,
        "port": port,
        "verbose": False,
    }
    if mode == "SSH" and config.strict_host_keys:
        device["ssh_strict"] = True
        device["system_host_keys"] = True
    return device


def _connect_and_gather(
    host: str, config: ScanConfig, mode: str
) -> tuple[list[str], list[InventoryItem], str, list[str]]:
    """Connect via ``mode`` and run commands. Returns (outputs, inventory, hostname, extra_ips)."""
    log.info("Connecting to %s via %s", host, mode)
    conn = ConnectHandler(**_build_device(host, config, mode))
    try:
        hostname = parse_prompt(conn.find_prompt())
        outputs: list[str] = []
        inventory: list[InventoryItem] = []
        for cmd in DEFAULT_COMMANDS:
            output = conn.send_command(cmd)
            outputs.append(output)
            if cmd == "show inventory":
                inventory = [
                    InventoryItem(hostname=hostname, pid=i.pid, serial=i.serial)
                    for i in parse_inventory(output)
                ]
            if config.verbose:
                log.debug("%s output:\n%s", cmd, output)
        # capture any IPs from `show ip int brief` for dedupe
        try:
            ip_out = conn.send_command("show ip int brief | ex unass")
            extra_ips = parse_ip_addresses(ip_out)
        except Exception:  # noqa: BLE001
            extra_ips = []
        return outputs, inventory, hostname, extra_ips
    finally:
        try:
            conn.disconnect()
        except Exception as exc:  # noqa: BLE001
            log.debug("disconnect() from %s raised %s", host, type(exc).__name__)


class Scanner:
    """Crawl a network via CDP, starting from ``seeds``.

    Uses a ThreadPoolExecutor with dynamic re-submission: each discovered neighbor
    is submitted as a new task. A pending-work counter + Condition tracks completion
    since ``ThreadPoolExecutor`` has no built-in join-when-idle primitive.
    """

    def __init__(self, config: ScanConfig) -> None:
        self.config = config
        self._seen_lock = Lock()
        self._seen: set[str] = set()
        self._results_lock = Lock()
        self._neighbors: list[tuple[str, str, Neighbor]] = []
        self._inventory: list[InventoryItem] = []
        self._errors: list[ScanError] = []
        self._failed_ssh: set[str] = set()
        self._failed_telnet: set[str] = set()
        self._cv = Condition()
        self._pending = 0

    def _mark_seen(self, key: str) -> bool:
        with self._seen_lock:
            if key in self._seen:
                return False
            self._seen.add(key)
            return True

    def _submit(self, executor: ThreadPoolExecutor, host: str) -> None:
        with self._cv:
            self._pending += 1
        executor.submit(self._worker, executor, host)

    def _worker(self, executor: ThreadPoolExecutor, host: str) -> None:
        try:
            self._process_host(executor, host)
        except Exception as exc:  # noqa: BLE001
            log.exception("Unhandled worker error for %s", host)
            with self._results_lock:
                self._errors.append(ScanError(host=host, message=repr(exc), protocol="worker"))
        finally:
            with self._cv:
                self._pending -= 1
                if self._pending == 0:
                    self._cv.notify_all()

    def _try_connect(
        self, host: str, mode: str
    ) -> tuple[list[str], list[InventoryItem], str, list[str]] | None:
        try:
            return _connect_and_gather(host, self.config, mode)
        except NetmikoAuthenticationException as exc:
            log.warning("%s auth failure over %s: %s", host, mode, type(exc).__name__)
            with self._results_lock:
                self._errors.append(
                    ScanError(host=host, message=f"auth: {type(exc).__name__}", protocol=mode)
                )
            (self._failed_ssh if mode == "SSH" else self._failed_telnet).add(host)
            # Do NOT fall back to telnet on auth failure — lockout risk.
            raise
        except (NetmikoTimeoutException, OSError) as exc:
            log.warning("%s %s connection failed: %s", host, mode, type(exc).__name__)
            with self._results_lock:
                self._errors.append(ScanError(host=host, message=type(exc).__name__, protocol=mode))
            (self._failed_ssh if mode == "SSH" else self._failed_telnet).add(host)
            return None
        except Exception as exc:  # noqa: BLE001
            log.warning("%s %s error: %s", host, mode, type(exc).__name__)
            with self._results_lock:
                self._errors.append(ScanError(host=host, message=type(exc).__name__, protocol=mode))
            (self._failed_ssh if mode == "SSH" else self._failed_telnet).add(host)
            return None

    def _process_host(self, executor: ThreadPoolExecutor, host: str) -> None:
        result = None
        try:
            result = self._try_connect(host, "SSH")
        except NetmikoAuthenticationException:
            return  # skip telnet fallback on auth failure

        if result is None and self.config.telnet_enabled:
            try:
                result = self._try_connect(host, "Telnet")
            except NetmikoAuthenticationException:
                return

        if result is None:
            return

        outputs, inventory, hostname, extra_ips = result
        for extra in (*extra_ips, hostname):
            self._mark_seen(extra)

        neighbors = parse_cdp_neighbors(outputs)
        with self._results_lock:
            for item in inventory:
                if item not in self._inventory:
                    self._inventory.append(item)
            for n in neighbors:
                self._neighbors.append((hostname, host, n))

        for n in neighbors:
            if n.ip in self.config.excluded:
                continue
            if not self._mark_seen(n.ip):
                continue
            self._mark_seen(n.hostname)
            self._submit(executor, n.ip)

    def scan(self, seeds: Iterable[str]) -> dict[str, Any]:
        with ThreadPoolExecutor(max_workers=max(1, self.config.threads)) as executor:
            for seed in seeds:
                if seed in self.config.excluded:
                    continue
                if not self._mark_seen(seed):
                    continue
                self._submit(executor, seed)

            with self._cv:
                while self._pending > 0:
                    self._cv.wait()

        return {
            "neighbors": self._neighbors,
            "inventory": self._inventory,
            "errors": self._errors,
            "failed_ssh": self._failed_ssh,
            "failed_telnet": self._failed_telnet,
        }
