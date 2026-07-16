import pytest

from cdpcrawler.cli import _build_parser


def test_parser_defaults():
    args = _build_parser().parse_args([])
    assert args.threads == 8
    assert args.telnet is False
    assert args.strict_host_keys is False
    assert args.format == "xlsx"


def test_parser_mutually_exclusive_input_hosts():
    parser = _build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["-i", "hosts.txt", "-H", "10.0.0.1"])


def test_parser_threads_type():
    args = _build_parser().parse_args(["-T", "16"])
    assert args.threads == 16


def test_parser_version(capsys):
    with pytest.raises(SystemExit):
        _build_parser().parse_args(["--version"])
