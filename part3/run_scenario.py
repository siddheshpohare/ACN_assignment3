#!/usr/bin/env python3
"""Part 3 scenario - run once with the static (Part 2) controller and once with Part 3.

Scenario:  background UDP  h2 -> h3 at 1.8 Mbit/s saturates s2->s3 (2 Mbit/s link, util ~0.9).
           Then a NEW flow h1 -> h3 (ping + TCP iperf) is started.
  static : s1-s2-s3 (30 ms) beats s1-s4-s3 (35 ms)  -> shares the congested s2->s3 link
  aware  : s2->s3 cost x10 -> s1-s4-s3 chosen        -> uncongested path

  Terminal 1 (venv):  ryu-manager --observe-links --ofp-tcp-listen-port 6633 part2/part2_controller.py
  Terminal 2:         sudo python3 part3/run_scenario.py static
  (stop controller, start part3/part3_controller.py instead)
  Terminal 2:         sudo python3 part3/run_scenario.py aware
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
from mn_utils import dump_flows, file_size, iperf_mbps, loss_pct, ping_rtts, read_from, results_dir  # noqa: E402
from p3_topo import make_net  # noqa: E402
from mininet.log import setLogLevel  # noqa: E402
from mininet.node import RemoteController  # noqa: E402

IDLE = int(os.environ.get("A3_IDLE", "10"))


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else "static"  # static | aware
    setLogLevel("warning")
    out = results_dir()
    plog = os.path.join(out, "p2_paths.log" if label == "static" else "p3_paths.log")
    net = make_net()
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6633)
    net.start()
    h1, h2, h3 = net.get("h1", "h2", "h3")
    res = {"label": label}
    try:
        time.sleep(8)
        net.pingAll(timeout="3")
        time.sleep(IDLE + 3)  # clean slate: all flows expired
        h3.cmd("iperf -s -u > /dev/null 2>&1 &")
        h3.cmd("iperf -s > /dev/null 2>&1 &")
        off = file_size(plog)
        h2.cmd("iperf -c %s -u -b 1.8M -t 40 > %s/p3_bg_%s.txt 2>&1 &" % (h3.IP(), out, label))
        time.sleep(7)  # >= 2-3 polling periods so the controller has seen the load
        dump_flows(["s1", "s2", "s3", "s4"], os.path.join(out, "p3_%s_flows_background.txt" % label))

        ping = h1.cmd("ping -c 10 -i 0.5 %s" % h3.IP())  # NEW flow h1 -> h3
        r = ping_rtts(ping)
        res["ping_avg_rtt_ms"] = sum(r) / len(r) if r else None
        res["ping_loss_pct"] = loss_pct(ping)
        res["tcp_iperf_h1_h3_mbps"] = iperf_mbps(h1.cmd("iperf -c %s -t 10 -f m" % h3.IP()))
        dump_flows(["s1", "s2", "s3", "s4"], os.path.join(out, "p3_%s_flows_test.txt" % label))
        res["controller_path_log"] = read_from(plog, off).strip().splitlines()
    finally:
        h2.cmd("kill %iperf; pkill -f 'iperf -c' ; pkill iperf")
        with open(os.path.join(out, "p3_%s.json" % label), "w") as f:
            json.dump(res, f, indent=2)
        print(json.dumps(res, indent=2))
        net.stop()


if __name__ == "__main__":
    main()
