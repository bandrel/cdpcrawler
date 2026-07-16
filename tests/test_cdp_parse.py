from cdpcrawler.cdp_parse import (
    expand_exclusions,
    parse_cdp_neighbors,
    parse_hostfile,
    parse_inventory,
    parse_ip_addresses,
    parse_prompt,
    validate_host,
)

SAMPLE_CDP = """
Device ID: switch01.example.com
Entry address(es):
  IP address: 10.0.0.2
Platform: cisco WS-C2960X-24TS-L,  Capabilities: Switch IGMP
Interface: GigabitEthernet0/1

Device ID: router-a.example.com
Entry address(es):
  IPv4 Address: 10.0.0.3
Platform: cisco ISR4331,  Capabilities: Router Switch IGMP
Interface: GigabitEthernet0/2
"""


def test_parse_cdp_neighbors_extracts_switches():
    neighbors = parse_cdp_neighbors([SAMPLE_CDP])
    hostnames = {n.hostname for n in neighbors}
    assert "switch01" in hostnames
    ips = {n.ip for n in neighbors}
    assert "10.0.0.2" in ips


def test_parse_cdp_neighbors_empty():
    assert parse_cdp_neighbors([""]) == []


def test_parse_prompt():
    assert parse_prompt("switch01#") == "switch01"
    assert parse_prompt("router>") == "router"


def test_parse_ip_addresses():
    text = "GigabitEthernet0/1 10.0.0.1 YES manual up up"
    assert parse_ip_addresses(text) == ["10.0.0.1"]


def test_parse_inventory():
    text = 'NAME: "Chassis", DESCR: "foo"\nPID: WS-C2960X-24TS-L    , VID: V03  , SN: ABC12345'
    items = parse_inventory(text)
    assert len(items) == 1
    assert items[0].pid == "WS-C2960X-24TS-L"
    assert items[0].serial == "ABC12345"


def test_expand_exclusions_cidr_and_ip():
    excluded = expand_exclusions(["10.0.0.0/30", "192.168.1.5", "not-a-cidr", ""])
    # /30 has 2 usable hosts (network + broadcast excluded by ipaddress.hosts())
    assert "10.0.0.1" in excluded
    assert "192.168.1.5" in excluded
    # invalid entry silently skipped
    assert "not-a-cidr" not in excluded


def test_expand_exclusions_bad_entry_does_not_raise():
    # This is the fix for cdpscanner.py:255-261 aborting the whole run.
    expand_exclusions(["garbage", "10.0.0.0/24"])


def test_parse_hostfile_skips_comments_and_dedupes():
    text = """
# a comment
10.0.0.1
10.0.0.1  # dup
10.0.0.2 # inline comment

10.0.0.3
"""
    assert parse_hostfile(text) == ["10.0.0.1", "10.0.0.2", "10.0.0.3"]


def test_validate_host_accepts_ip():
    assert validate_host("10.0.0.1") is True


def test_validate_host_rejects_garbage():
    # The bug in the original was that validate_host referenced a module global
    # `device` instead of its `host` parameter. Regression test.
    assert validate_host("!!not a host!!") is False
