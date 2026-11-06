"""Part 1 - PROACTIVE controller.
All rules are pushed when a switch connects, BEFORE any traffic.  No table-miss
rule, so unmatched packets are dropped and no Packet-In is expected.

Port map comes from p1_topo.py link order (verify: sudo ovs-ofctl -O OpenFlow13 show s1):
  s1: h1=1 h2=2 h3=3 (to s2)=4      s2: h4=1 h5=2 (to s1)=3
MACs are 00:00:00:00:00:0N (autoSetMacs=True).

Run (venv):  ryu-manager --ofp-tcp-listen-port 6633 part1/proactive_controller.py
"""
import os

from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from ryu.lib import hub
from ryu.ofproto import ofproto_v1_3

MODE = "proactive"
mac = lambda n: "00:00:00:00:00:%02x" % n

PORT_MAP = {
    1: {mac(1): 1, mac(2): 2, mac(3): 3, mac(4): 4, mac(5): 4},
    2: {mac(4): 1, mac(5): 2, mac(1): 3, mac(2): 3, mac(3): 3},
}


class ProactiveSwitch(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.packet_in_count = 0
        self.rules_installed = 0
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        res = os.environ.get("A3_RESULTS", os.path.join(root, "results"))
        os.makedirs(res, exist_ok=True)
        self.count_file = os.path.join(res, "p1_%s_packetin.txt" % MODE)
        hub.spawn(self._writer)

    def _writer(self):
        while True:
            with open(self.count_file, "w") as f:
                f.write(str(self.packet_in_count))
            hub.sleep(1)

    def add_flow(self, dp, prio, match, actions):
        p, o = dp.ofproto_parser, dp.ofproto
        inst = [p.OFPInstructionActions(o.OFPIT_APPLY_ACTIONS, actions)]
        dp.send_msg(p.OFPFlowMod(datapath=dp, priority=prio, match=match, instructions=inst))
        self.rules_installed += 1

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def features(self, ev):
        dp = ev.msg.datapath
        p, o = dp.ofproto_parser, dp.ofproto
        # ARP/broadcast: flood (the topology is a tree, so flooding is loop-free)
        self.add_flow(dp, 5, p.OFPMatch(eth_dst="ff:ff:ff:ff:ff:ff"), [p.OFPActionOutput(o.OFPP_FLOOD)])
        # one unicast rule per destination host
        for dst, port in PORT_MAP.get(dp.id, {}).items():
            self.add_flow(dp, 10, p.OFPMatch(eth_dst=dst), [p.OFPActionOutput(port)])
        self.logger.info("proactive: s%d programmed, %d rules total", dp.id, self.rules_installed)

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in(self, ev):  # should stay at 0
        self.packet_in_count += 1
