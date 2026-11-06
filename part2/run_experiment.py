#!/usr/bin/env python3
"""Part 2 experiment: path choice, then change a link property and show the path flips.

Terminal 1 (venv):  ryu-manager --observe-links --ofp-tcp-listen-port 6633 part2/part2_controller.py
Terminal 2:         sudo python3 part2/run_experiment.py        (A3_DATAPATH=user after sudo if needed)
Test: h1 -> h3.  Upper path s1-s2-s3 = 20+10 = 30 ms ; lower path s1-s4-s3 = 15+20 = 35 ms.
Then s2-s3 delay is raised 10 -> 40 ms (both in tc and in config/link_metrics.json):
upper = 60 ms, lower = 35 ms  =>  the controller must switch to s1-s4-s3.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
from mn_utils import (ROOT, dump_flows, file_size, loss_pct, ping_rtts, read_from, results_dir)  # noqa: E402
from p3_topo import make_net  # noqa: E402
from mininet.log import setLogLevel  # noqa: E402
from mininet.node import RemoteController  # noqa: E402

METRICS = os.environ.get("A3_METRICS_FILE", os.path.join(ROOT, "config", "link_metrics.json"))
IDLE = int(os.environ.get("A3_IDLE", "10"))


def measure(net, tag, out, plog):
    off = file_size(plog)
    h1, h3 = net.get("h1", "h3")
    ping = h1.cmd("ping -c 10 -i 0.3 %s" % h3.IP())
    r = ping_rtts(ping)
    dump_flows(["s1", "s2", "s3", "s4"], os.path.join(out, "p2_flows_%s.txt" % tag))
    return {"avg_rtt_ms": sum(r) / len(r) if r else None, "min_rtt_ms": min(r) if r else None,
            "loss_pct": loss_pct(ping), "controller_path_log": read_from(plog, off).strip().splitlines()}


def main():
    setLogLevel("warning")
    out = results_dir()
    plog = os.path.join(out, "p2_paths.log")
    original = open(METRICS).read()
    net = make_net()
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6633)
    net.start()
    res = {}
    try:
        time.sleep(8)  # LLDP topology discovery
        res["connectivity_pingall_loss_pct"] = net.pingAll(timeout="3")
        time.sleep(IDLE + 3)  # let the pingall flows expire so the next ping is routed afresh
        res["before_change"] = measure(net, "before", out, plog)

        # ---- change one link property (tc delay + controller metric) ----
        s2, s3 = net.get("s2", "s3")
        for link in net.linksBetween(s2, s3):
            for intf in (link.intf1, link.intf2):
                intf.config(bw=2, delay="40ms")  # re-apply full shaping, new delay
        cfg = json.loads(original)
        cfg["links"]["2-3"]["delay"] = 40
        with open(METRICS, "w") as f:
            json.dump(cfg, f, indent=2)
        time.sleep(IDLE + 3)  # old flows expire (no traffic) -> next flow is recomputed
        res["after_s2s3_delay_40ms"] = measure(net, "after", out, plog)
    finally:
        with open(METRICS, "w") as f:  # always restore the original metrics
            f.write(original)
        with open(os.path.join(out, "p2_result.json"), "w") as f:
            json.dump(res, f, indent=2)
        print(json.dumps(res, indent=2))
        net.stop()


if __name__ == "__main__":
    main()
