"""Shared base controller for Parts 2 and 3: topology graph, host learning,
Dijkstra path selection, flow installation along the path (both directions).

Environment variables (all optional):
  A3_METRIC        delay (default) | bw
  A3_METRICS_FILE  path to link_metrics.json   (default <root>/config/link_metrics.json)
  A3_IDLE          idle timeout of installed path flows, seconds (default 10)
  A3_RESULTS       results directory (default <root>/results)
"""
import heapq
import json
import os
import time

from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from ryu.lib.packet import ether_types, ethernet, packet
from ryu.ofproto import ofproto_v1_3
from ryu.topology.api import get_link, get_switch

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def dijkstra(graph, cost, src, dst):
    """graph: {u: {v: port}}, cost(u, v) -> float. Returns (path, total_cost) or (None, inf)."""
    dist, prev, heap = {src: 0.0}, {}, [(0.0, src)]
    while heap:
        d, u = heapq.heappop(heap)
        if u == dst:
            break
        if d > dist.get(u, float("inf")):
            continue
        for v in graph.get(u, {}):
            nd = d + cost(u, v)
            if nd < dist.get(v, float("inf")):
                dist[v], prev[v] = nd, u
                heapq.heappush(heap, (nd, v))
    if dst not in dist:
        return None, float("inf")
    path, n = [dst], dst
    while n != src:
        n = prev[n]
        path.append(n)
    return path[::-1], dist[dst]


def host_name(mac):  # autoSetMacs: 00:00:00:00:00:0N  ->  hN
    return "h%d" % int(mac.split(":")[-1], 16)


class PathController(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]
    LOG_NAME = "p2"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.datapaths = {}
        self.hosts = {}  # mac -> (dpid, port)
        self.metric = os.environ.get("A3_METRIC", "delay")
        self.metrics_file = os.environ.get(
            "A3_METRICS_FILE", os.path.join(ROOT, "config", "link_metrics.json"))
        self.idle = int(os.environ.get("A3_IDLE", "10"))
        res = os.environ.get("A3_RESULTS", os.path.join(ROOT, "results"))
        os.makedirs(res, exist_ok=True)
        self.path_log = os.path.join(res, "%s_paths.log" % self.LOG_NAME)
        self.logger.info("metric=%s metrics_file=%s idle=%ss", self.metric, self.metrics_file, self.idle)

    # ---------------- link metrics / cost ----------------
    def load_metrics(self):
        with open(self.metrics_file) as f:
            return json.load(f)["links"]

    def link_params(self, u, v):
        return self.load_metrics().get("%d-%d" % (min(u, v), max(u, v)))

    def base_cost(self, u, v):
        m = self.link_params(u, v)
        if m is None:
            return 1000.0
        if self.metric == "bw":
            return 100.0 / m["bw"]  # higher bandwidth -> lower cost
        return float(m["delay"])    # lower delay -> lower cost

    def link_cost(self, u, v, port):
        """Hook: Part 3 overrides this to add congestion. `port` = egress port on u."""
        return self.base_cost(u, v)

    # ---------------- topology ----------------
    def build_graph(self):
        graph = {}
        for l in get_link(self, None):
            graph.setdefault(l.src.dpid, {})[l.dst.dpid] = l.src.port_no
        return graph

    def inter_ports(self):
        return {(l.src.dpid, l.src.port_no) for l in get_link(self, None)}

    def edge_ports(self, dpid, inter):
        sw = [s for s in get_switch(self, dpid)]
        if not sw:
            return []
        return [p.port_no for p in sw[0].ports
                if p.port_no < ofproto_v1_3.OFPP_MAX and (dpid, p.port_no) not in inter]

    def compute_path(self, s_dpid, d_dpid):
        graph = self.build_graph()
        if s_dpid == d_dpid:
            return [s_dpid], 0.0, graph
        cost = lambda u, v: self.link_cost(u, v, graph[u][v])
        path, total = dijkstra(graph, cost, s_dpid, d_dpid)
        return path, total, graph

    # ---------------- OpenFlow plumbing ----------------
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features(self, ev):
        dp = ev.msg.datapath
        self.datapaths[dp.id] = dp
        p = dp.ofproto_parser
        # table-miss -> controller (also carries LLDP for topology discovery)
        self.add_flow(dp, 0, p.OFPMatch(),
                      [p.OFPActionOutput(dp.ofproto.OFPP_CONTROLLER, dp.ofproto.OFPCML_NO_BUFFER)])

    def add_flow(self, dp, prio, match, actions, idle=0):
        p, o = dp.ofproto_parser, dp.ofproto
        inst = [p.OFPInstructionActions(o.OFPIT_APPLY_ACTIONS, actions)]
        dp.send_msg(p.OFPFlowMod(datapath=dp, priority=prio, match=match,
                                 instructions=inst, idle_timeout=idle))

    def packet_out(self, dp, in_port, ports, data):
        p, o = dp.ofproto_parser, dp.ofproto
        dp.send_msg(p.OFPPacketOut(datapath=dp, buffer_id=o.OFP_NO_BUFFER, in_port=in_port,
                                   actions=[p.OFPActionOutput(x) for x in ports], data=data))

    def flood_edge(self, data, src_dpid, in_port):
        """Loop-free ARP/unknown-unicast flooding: only host-facing (edge) ports."""
        inter = self.inter_ports()
        if not inter:
            self.logger.warning("topology not discovered yet - dropping packet")
            return
        for dpid, dp in self.datapaths.items():
            ports = [x for x in self.edge_ports(dpid, inter) if not (dpid == src_dpid and x == in_port)]
            if ports:
                self.packet_out(dp, in_port if dpid == src_dpid else dp.ofproto.OFPP_CONTROLLER, ports, data)

    def install_path(self, path, graph, src_loc, dst_loc, src, dst):
        """Forward flows along `path`, reverse flows along the reversed path."""
        fwd = {}
        for i, dpid in enumerate(path):
            fwd[dpid] = graph[dpid][path[i + 1]] if i + 1 < len(path) else dst_loc[1]
        rev = {}
        for i, dpid in enumerate(path):
            rev[dpid] = graph[dpid][path[i - 1]] if i > 0 else src_loc[1]
        for dpid in path:
            dp = self.datapaths[dpid]
            p = dp.ofproto_parser
            self.add_flow(dp, 10, p.OFPMatch(eth_src=src, eth_dst=dst), [p.OFPActionOutput(fwd[dpid])], self.idle)
            self.add_flow(dp, 10, p.OFPMatch(eth_src=dst, eth_dst=src), [p.OFPActionOutput(rev[dpid])], self.idle)
        return fwd

    def log_path(self, src, dst, path, total):
        line = "%s PATH %s->%s : %s cost=%.1f" % (time.strftime("%H:%M:%S"), host_name(src), host_name(dst),
                                                  "-".join("s%d" % d for d in path), total)
        self.logger.info(line)
        with open(self.path_log, "a") as f:
            f.write(line + "\n")

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in(self, ev):
        msg = ev.msg
        dp = msg.datapath
        in_port = msg.match["in_port"]
        eth = packet.Packet(msg.data).get_protocol(ethernet.ethernet)
        if eth is None or eth.ethertype in (ether_types.ETH_TYPE_LLDP, ether_types.ETH_TYPE_IPV6):
            return
        src, dst = eth.src, eth.dst
        if (dp.id, in_port) not in self.inter_ports() and self.inter_ports():
            self.hosts[src] = (dp.id, in_port)  # host attachment point
        s_loc, d_loc = self.hosts.get(src), self.hosts.get(dst)
        if int(dst.split(":")[0], 16) & 1 or s_loc is None or d_loc is None:  # broadcast/multicast/unknown
            self.flood_edge(msg.data, dp.id, in_port)
            return
        path, total, graph = self.compute_path(s_loc[0], d_loc[0])
        if path is None:
            self.logger.warning("no path %s -> %s", src, dst)
            return
        fwd = self.install_path(path, graph, s_loc, d_loc, src, dst)
        self.log_path(src, dst, path, total)
        if dp.id in fwd:  # send the buffered first packet on its way
            self.packet_out(dp, in_port, [fwd[dp.id]], msg.data)
