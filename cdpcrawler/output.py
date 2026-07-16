from __future__ import annotations

import csv
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from .models import InventoryItem, Neighbor, ScanError

FORMULA_TRIGGERS = ("=", "+", "-", "@")


def _sanitize(value: Any) -> Any:
    """Prefix strings that Excel would parse as formulas with an apostrophe."""
    if isinstance(value, str) and value.startswith(FORMULA_TRIGGERS):
        return "'" + value
    return value


def _sanitize_row(row: Iterable[Any]) -> list[Any]:
    return [_sanitize(v) for v in row]


def write_xlsx(
    path: str | Path,
    *,
    neighbors: list[tuple[str, str, Neighbor]],
    inventory: list[InventoryItem],
    errors: list[ScanError],
) -> None:
    wb = Workbook()
    inv_ws = wb.active
    inv_ws.title = "Inventory"
    inv_ws.append(["Hostname", "Device Model", "Serial Number"])
    for item in inventory:
        inv_ws.append(_sanitize_row([item.hostname, item.pid, item.serial]))

    nb_ws = wb.create_sheet("Neighbors")
    nb_ws.append(["Hostname", "IP Address", "Neighbor Hostname", "Neighbor IP", "Neighbor Model"])
    seen: set[tuple[str, str, str, str, str]] = set()
    for hostname, host_ip, n in neighbors:
        row = (hostname, host_ip, n.hostname, n.ip, n.model)
        if row in seen:
            continue
        seen.add(row)
        nb_ws.append(_sanitize_row(list(row)))

    err_ws = wb.create_sheet("Errors")
    err_ws.append(["Hostname", "Error", "Protocol"])
    for e in errors:
        err_ws.append(_sanitize_row([e.host, e.message, e.protocol]))

    wb.save(str(path))


def write_csv(
    path: str | Path,
    *,
    neighbors: list[tuple[str, str, Neighbor]],
) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["Hostname", "IP Address", "Neighbor Hostname", "Neighbor IP", "Neighbor Model"]
        )
        seen = set()
        for hostname, host_ip, n in neighbors:
            row = (hostname, host_ip, n.hostname, n.ip, n.model)
            if row in seen:
                continue
            seen.add(row)
            writer.writerow(row)


def write_json(
    path: str | Path,
    *,
    neighbors: list[tuple[str, str, Neighbor]],
    inventory: list[InventoryItem],
    errors: list[ScanError],
) -> None:
    payload = {
        "neighbors": [
            {
                "hostname": h,
                "ip": ip,
                "neighbor_hostname": n.hostname,
                "neighbor_ip": n.ip,
                "neighbor_model": n.model,
            }
            for h, ip, n in neighbors
        ],
        "inventory": [
            {"hostname": i.hostname, "pid": i.pid, "serial": i.serial} for i in inventory
        ],
        "errors": [{"host": e.host, "error": e.message, "protocol": e.protocol} for e in errors],
    }
    Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
