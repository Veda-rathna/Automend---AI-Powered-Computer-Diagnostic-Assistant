import socket
from collections import namedtuple

import pytest

from automend_research import collectors as c
from automend_research.telemetry_adapter import snapshot_from_legacy
from .test_telemetry_adapter import LEGACY

Lin = namedtuple("Lin", "busy_time")
Win = namedtuple("Win", "read_time write_time")


def counters(seq):
    it = iter(seq)
    return lambda perdisk=True: next(it)


def test_disk_busy_from_busy_time():
    out = c.disk_io_busy(1.0, counters([{"sda": Lin(1000)}, {"sda": Lin(1950)}]), lambda s: None)
    assert out["disk_io.busy_percent"][0] == 95.0


def test_disk_busy_windows_approximation_is_capped_and_labelled():
    out = c.disk_io_busy(1.0, counters([{"C": Win(0, 0)}, {"C": Win(900, 800)}]), lambda s: None)
    val, _, note = out["disk_io.busy_percent"]
    assert val == 100.0 and "approximation" in note


def test_network_probe_dns_failure():
    def bad(*a, **k):
        raise socket.gaierror("no dns")
    out = c.network_probe("example.invalid", _resolve=bad)
    assert out == {"network.dns_resolution_ok": (False, "socket.getaddrinfo", "host=example.invalid; gaierror")}


def test_network_probe_loss_and_latency():
    calls = {"n": 0}

    class Sock:
        def close(self):
            pass

    def connect(addr, timeout):
        calls["n"] += 1
        if calls["n"] % 2:
            raise OSError("timeout")
        return Sock()
    out = c.network_probe("h", attempts=4, _resolve=lambda *a, **k: [(0, 0, 0, "", ("1.2.3.4", 443))],
                          _connect=connect)
    assert out["network.packet_loss_percent"][0] == 50.0 and "network.latency_ms" in out


def test_smart_flag_from_wmi_rows():
    Row = namedtuple("Row", "PredictFailure")

    class Conn:
        def MSStorageDriver_FailurePredictStatus(self):
            return [Row(False), Row(True)]
    assert c.windows_smart_warning(lambda: Conn())["storage.smart_warning"][0] is True


def test_smart_unavailable_is_absent():
    def fail():
        raise PermissionError("access denied")
    assert c.windows_smart_warning(fail) == {}


def test_extra_values_fill_snapshot():
    extra = {"disk_io.busy_percent": (97.0, "psutil.disk_io_counters", "x"),
             "process.top_cpu_percent": (60.0, "psutil", "x"), "process.top_cpu_name": ("miner.exe", "psutil", "x")}
    s = snapshot_from_legacy(LEGACY, "S", extra=extra)
    assert s.value("disk_io.busy_percent") == 97.0 and s.value("process.top_cpu_name") == "miner.exe"
    assert s.provenance["extra_collectors"]


@pytest.mark.integration
def test_local_collectors_run_without_network():
    out = c.collect_extra(interval_s=0.2, network_host=None)
    assert "process.top_cpu_percent" in out
    assert not any(k.startswith("network.") for k in out)
