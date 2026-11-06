"""Part 2 - link-metric path selection (default metric: delay; A3_METRIC=bw for bandwidth).

Run (venv, from the A3 folder):
  ryu-manager --observe-links --ofp-tcp-listen-port 6633 part2/part2_controller.py
Then:  sudo python3 topo/p3_topo.py      (wait ~8 s for LLDP discovery before pinging)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
# Importing the topology API HERE (not only inside sdn_base) is what makes ryu-manager
# auto-load ryu.topology.switches (LLDP link discovery). Keep this line above sdn_base.
import ryu.topology.api  # noqa: E402,F401
from sdn_base import PathController  # noqa: E402


class Part2Controller(PathController):
    LOG_NAME = "p2"
    # All behaviour (topology graph, host learning, Dijkstra on static link cost,
    # bidirectional flow install) lives in common/sdn_base.py.