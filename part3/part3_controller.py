"""Part 3 - congestion-aware routing.
Extends the Part 2 controller: polls port statistics every A3_POLL seconds, estimates the
utilisation of each inter-switch link direction, and multiplies that link's cost by
A3_PENALTY when utilisation > A3_UTIL_THRESHOLD.  Only NEW flows use the updated costs.

utilisation(u->v) = (delta tx_bytes of u's egress port * 8) / (delta t * link_bw)

Run (venv, from the A3 folder):
  ryu-manager --observe-links --ofp-tcp-listen-port 6633 part3/part3_controller.py
"""
import os
import sys
import time

from ryu.controller import ofp_event
from ryu.controller.handler import MAIN_DISPATCHER, set_ev_cls
from ryu.lib import hub

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
# Importing the topology API HERE (not only inside sdn_base) is what makes ryu-manager
# auto-load ryu.topology.switches (LLDP link discovery). Keep this line above sdn_base.
import ryu.topology.api  # noqa: E402,F401
from sdn_base import PathController  # noqa: E402


class Part3Controller(PathController):
    LOG_NAME = "p3"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.threshold = float(os.environ.get("A3_UTIL_THRESHOLD", "0.7"))
        self.penalty = float(os.environ.get("A3_PENALTY", "10"))
        self.poll = float(os.environ.get("A3_POLL", "2"))
        self.prev = {}   # (dpid, port) -> (tx_bytes, time)
        self.util = {}   # (dpid, port) -> utilisation 0..1+
        self.state = {}  # (dpid, port) -> congested?
        self.util_log = os.path.join(os.path.dirname(self.path_log), "p3_util.log")
        self.logger.info("congestion rule: util > %.2f -> cost x %.1f (poll %.1fs)",
                         self.threshold, self.penalty, self.poll)
        hub.spawn(self._monitor)

    # ---- statistics collection ----
    def _monitor(self):
        while True:
            for dp in list(self.datapaths.values()):
                p = dp.ofproto_parser
                dp.send_msg(p.OFPPortStatsRequest(dp, 0, dp.ofproto.OFPP_ANY))
            hub.sleep(self.poll)

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def _stats_reply(self, ev):
        dpid, now = ev.msg.datapath.id, time.time()
        graph = self.build_graph()
        port_to_nbr = {port: v for v, port in graph.get(dpid, {}).items()}
        for st in ev.msg.body:
            key = (dpid, st.port_no)
            if key in self.prev and st.port_no in port_to_nbr:
                pb, pt = self.prev[key]
                bw = (self.link_params(dpid, port_to_nbr[st.port_no]) or {}).get("bw", 1)
                util = ((st.tx_bytes - pb) * 8.0 / max(now - pt, 1e-3)) / (bw * 1e6)
                self.util[key] = util
                congested = util > self.threshold
                if congested != self.state.get(key, False):
                    self.logger.info("s%d->s%d %s (util=%.2f)", dpid, port_to_nbr[st.port_no],
                                     "CONGESTED" if congested else "recovered", util)
                self.state[key] = congested
                if util > 0.05:
                    with open(self.util_log, "a") as f:
                        f.write("%s s%d->s%d util=%.2f\n" % (time.strftime("%H:%M:%S"), dpid,
                                                              port_to_nbr[st.port_no], util))
            self.prev[key] = (st.tx_bytes, now)

    # ---- congestion rule ----
    def link_cost(self, u, v, port):
        base = self.base_cost(u, v)
        return base * self.penalty if self.util.get((u, port), 0.0) > self.threshold else base