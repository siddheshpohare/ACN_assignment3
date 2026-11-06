#!/usr/bin/env python3
"""Part 1 experiment: first-packet latency, Packet-In count, throughput, flow tables.

Terminal 1 (venv):  ryu-manager --ofp-tcp-listen-port 6633 part1/reactive_controller.py   (or proactive_controller.py)
Terminal 2:         sudo python3 part1/run_experiment.py reactive      (or proactive)
                    (add  A3_DATAPATH=user  after sudo if there is no kernel OVS module)
Restart the controller between modes so counters/flows start clean.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
from mn_utils import dump_flows, iperf_mbps, ping_rtts, results_dir  # noqa: E402
from p1_topo import make_net  # noqa: E402
from mininet.log import setLogLevel  # noqa: E402
from mininet.node import RemoteController  # noqa: E402


def count(mode):
    time.sleep(1.5)  # controller flushes its counter once per second
    with open(os.path.join(results_dir(), "p1_%s_packetin.txt" % mode)) as f:
        return int(f.read().strip() or 0)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "reactive"
    setLogLevel("warning")
    net = make_net()
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6633)
    net.start()
    time.sleep(4)  # let switches connect / proactive rules get installed
    for h in net.hosts:  # IPv6 chatter would add unrelated Packet-Ins to the count
        h.cmd("sysctl -w net.ipv6.conf.all.disable_ipv6=1")
    h1, h4 = net.get("h1", "h4")
    out_dir, res = results_dir(), {"mode": mode}

    res["packet_in_before"] = count(mode)
    dump_flows(["s1", "s2"], os.path.join(out_dir, "p1_%s_flows_before.txt" % mode))

    ping = h1.cmd("ping -c 10 -i 0.5 %s" % h4.IP())          # h1 (s1) -> h4 (s2): crosses both switches
    rtts = ping_rtts(ping)
    res["first_ping_ms"] = rtts[0] if rtts else None
    res["avg_rest_ms"] = (sum(rtts[1:]) / max(1, len(rtts) - 1)) if len(rtts) > 1 else (rtts[0] if rtts else None)
    res["packet_in_after_ping"] = count(mode)

    res["pingall_loss_pct"] = net.pingAll(timeout="2")
    h4.cmd("iperf -s &")
    time.sleep(1)
    res["iperf_h1_h4_mbps"] = iperf_mbps(h1.cmd("iperf -c %s -t 5 -f m" % h4.IP()))
    h4.cmd("kill %iperf")
    res["packet_in_total"] = count(mode)
    res["packet_in_during_test"] = res["packet_in_total"] - res["packet_in_before"]

    flows = dump_flows(["s1", "s2"], os.path.join(out_dir, "p1_%s_flows_after.txt" % mode))
    res["flow_entries"] = sum(1 for l in flows.splitlines() if "cookie" in l)
    with open(os.path.join(out_dir, "p1_%s.json" % mode), "w") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))
    net.stop()


if __name__ == "__main__":
    main()
