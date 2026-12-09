"""LAN binding and host checks, without opening sockets or changing the firewall."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import run
from fragnade import network


@pytest.mark.parametrize("address", ["192.168.1.20", "10.0.0.5", "172.16.0.1", "172.31.255.254"])
def test_lan_addresses(address):
    assert network.private_address(address) == address


@pytest.mark.parametrize("address", ["0.0.0.0", "127.0.0.1", "8.8.8.8", "172.32.0.1", "localhost", "::1", "192.168.1.20.evil.example"])
def test_refuses_wildcards_public_addresses_and_names(address):
    with pytest.raises(ValueError):
        network.private_address(address)


def test_host_allowlist_is_exact_and_lan_is_opt_in(monkeypatch):
    monkeypatch.delenv("FRAGNADE_LAN_HOST", raising=False)
    assert network.allowed_hosts() == network.LOCAL_HOSTS
    monkeypatch.setenv("FRAGNADE_LAN_HOST", "192.168.1.20")
    assert network.allowed_hosts() == network.LOCAL_HOSTS | {"192.168.1.20"}
    assert "192.168.1.21" not in network.allowed_hosts()
    assert "evil.example" not in network.allowed_hosts()


@pytest.mark.parametrize("args,expected", [([], "127.0.0.1"), (["--lan"], "192.168.1.20"), (["--lan", "10.0.0.5"], "10.0.0.5")])
def test_launcher_binds_to_only_the_selected_interface(monkeypatch, args, expected, capsys):
    serve = Mock()
    monkeypatch.setitem(sys.modules, "uvicorn", SimpleNamespace(run=serve))
    monkeypatch.setattr(sys, "argv", ["run.py", "--no-browser", *args])
    monkeypatch.setattr(run, "in_venv", lambda: True)
    monkeypatch.setattr(run, "build_web", lambda: None)
    monkeypatch.setattr(network, "lan_address", lambda: "192.168.1.20")
    monkeypatch.setenv("FRAGNADE_LAN_HOST", "192.168.1.99")
    run.main()
    assert serve.call_args.kwargs["host"] == expected
    assert f"http://{expected}:8000" in capsys.readouterr().out
    assert expected in network.allowed_hosts()
    if not args:
        assert "192.168.1.99" not in network.allowed_hosts()


def test_launcher_rejects_a_public_binding(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["run.py", "--no-browser", "--lan", "8.8.8.8"])
    monkeypatch.setattr(run, "in_venv", lambda: True)
    monkeypatch.setattr(run, "build_web", lambda: None)
    with pytest.raises(SystemExit) as error:
        run.main()
    assert error.value.code == 2
