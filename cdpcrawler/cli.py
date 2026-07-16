from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys
from pathlib import Path

from . import __version__
from .cdp_parse import expand_exclusions, parse_hostfile, validate_host
from .models import ScanConfig
from .output import write_csv, write_json, write_xlsx
from .scanner import Scanner

log = logging.getLogger("cdpcrawler")


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cdpscanner",
        description="Crawl a network via CDP over SSH (with optional Telnet fallback).",
    )
    p.add_argument("--version", action="version", version=f"cdpcrawler {__version__}")
    seed = p.add_mutually_exclusive_group()
    seed.add_argument(
        "-i",
        "--inputfile",
        type=Path,
        help="Path to a file with one host per line. `#` starts a comment.",
    )
    seed.add_argument(
        "-H", "--hosts", help="Comma-separated list of seed hosts (IPs or hostnames)."
    )
    p.add_argument("-u", "--username", help="Username. Prompted if not given.")
    p.add_argument(
        "--password-from-env",
        metavar="VAR",
        help="Read password from env var VAR (avoids leaking creds via argv).",
    )
    p.add_argument(
        "--password-file",
        type=Path,
        help="Read password from the first line of this file.",
    )
    p.add_argument(
        "-e",
        "--exclusions",
        default="",
        help="Comma-separated hosts/CIDRs to exclude from the scan.",
    )
    p.add_argument(
        "-t",
        "--telnet",
        action="store_true",
        help="Enable Telnet fallback on connection failure (WARNING: cleartext).",
    )
    p.add_argument(
        "--strict-host-keys",
        action="store_true",
        help="Require SSH host-key verification (recommended).",
    )
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument("-T", "--threads", type=int, default=8)
    p.add_argument(
        "-o", "--output", type=Path, default=Path("output.xlsx"), help="Primary xlsx output path."
    )
    p.add_argument(
        "--format",
        choices=("xlsx", "csv", "json"),
        default="xlsx",
        help="Output format (xlsx is always written; csv/json is additional).",
    )
    p.add_argument(
        "-g",
        "--graph",
        type=Path,
        help="Also render a network diagram (PNG). Requires graphviz + pydot.",
    )
    return p


def _resolve_password(args: argparse.Namespace) -> str:
    if args.password_from_env:
        pw = os.environ.get(args.password_from_env)
        if not pw:
            log.error("Env var %s is not set or empty.", args.password_from_env)
            sys.exit(2)
        return pw
    if args.password_file:
        return args.password_file.read_text(encoding="utf-8").splitlines()[0]
    return getpass.getpass("Password: ")


def _resolve_seeds(args: argparse.Namespace) -> list[str]:
    seeds: list[str] = []
    if args.inputfile:
        if not args.inputfile.is_file():
            log.error("Input file not found: %s", args.inputfile)
            sys.exit(2)
        seeds.extend(parse_hostfile(args.inputfile.read_text(encoding="utf-8")))
    elif args.hosts:
        seeds.extend(h.strip() for h in args.hosts.split(",") if h.strip())
    else:
        if sys.stdin.isatty():
            entered = input("Enter Switch Hostname or IP Address: ").strip()
        else:
            entered = sys.stdin.readline().strip()
        if entered:
            seeds.append(entered)

    valid: list[str] = []
    for host in seeds:
        if validate_host(host):
            valid.append(host)
        else:
            log.warning("Skipping invalid host: %s", host)
    return valid


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    if args.telnet:
        log.warning(
            "Telnet fallback ENABLED. Credentials will be sent in cleartext "
            "if SSH fails. Only use on isolated management networks."
        )
    if not args.strict_host_keys:
        log.warning(
            "SSH host-key verification is disabled (TOFU/auto-add). "
            "Pass --strict-host-keys to require verification."
        )

    seeds = _resolve_seeds(args)
    if not seeds:
        log.error("No valid seed hosts. Nothing to scan.")
        return 2

    username = args.username or input("Username: ").strip()
    password = _resolve_password(args)

    config = ScanConfig(
        username=username,
        password=password,
        excluded=expand_exclusions(args.exclusions.split(",") if args.exclusions else []),
        threads=args.threads,
        telnet_enabled=args.telnet,
        strict_host_keys=args.strict_host_keys,
        verbose=args.verbose,
    )

    results = Scanner(config).scan(seeds)

    for host in results["failed_ssh"]:
        if host in results["failed_telnet"]:
            log.warning("%s failed both SSH and Telnet", host)

    write_xlsx(
        args.output,
        neighbors=results["neighbors"],
        inventory=results["inventory"],
        errors=results["errors"],
    )
    if args.format == "csv":
        write_csv(args.output.with_suffix(".csv"), neighbors=results["neighbors"])
    elif args.format == "json":
        write_json(
            args.output.with_suffix(".json"),
            neighbors=results["neighbors"],
            inventory=results["inventory"],
            errors=results["errors"],
        )

    if args.graph:
        from .graph import creategraph

        creategraph(args.output, args.graph)

    return 0


if __name__ == "__main__":
    sys.exit(main())
