"""Helpers shared by the Mininet experiment scripts (run with sudo python3)."""
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "topo"))


def results_dir():
    d = os.environ.get("A3_RESULTS", os.path.join(ROOT, "results"))
    os.makedirs(d, exist_ok=True)
    return d


def dump_flows(switches, outfile=None):
    """ovs-ofctl dump-flows for each switch; returns text (optionally saved)."""
    text = ""
    for s in switches:
        r = subprocess.run(["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", s],
                           capture_output=True, text=True)
        lines = [l.strip() for l in r.stdout.splitlines() if "NXST" not in l and "OFPST" not in l]
        text += "== %s ==\n%s\n" % (s, "\n".join(lines))
    if outfile:
        with open(outfile, "w") as f:
            f.write(text)
    return text


def ping_rtts(output):
    return [float(x) for x in re.findall(r"time=([\d.]+) ms", output)]


def loss_pct(output):
    m = re.search(r"([\d.]+)% packet loss", output)
    return float(m.group(1)) if m else None


def iperf_mbps(output):
    vals = re.findall(r"([\d.]+) Mbits/sec", output)
    return float(vals[-1]) if vals else None


def file_size(path):
    return os.path.getsize(path) if os.path.exists(path) else 0


def read_from(path, offset):
    if not os.path.exists(path):
        return ""
    with open(path) as f:
        f.seek(offset)
        return f.read()
