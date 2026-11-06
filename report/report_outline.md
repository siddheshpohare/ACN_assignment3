# COL7524 A3 - report skeleton (fill in numbers from results/*.json)
Names / entry numbers. Environment: WSL2 Ubuntu __, Python __, Mininet __, OVS __ (kernel|userspace), Ryu __.
Topology changes: p1/p3_topo.py only gained make_net() + A3_DATAPATH=user option; links/bw/delay unchanged.

## Part 1  Reactive vs proactive
Design (2-3 lines each). Table: first-ping RTT, avg later RTT, Packet-Ins, flow entries, iperf Mbps (p1_*.json).
Flow-table snippets (s1) for both. Trade-off paragraph: first-packet delay vs controller load vs rule count/foreknowledge.

## Part 2  Delay-based path selection
Assumption: delays read from config/link_metrics.json (controller cannot measure tc delay).
Graph from Ryu LLDP discovery; hosts learned from first packet; Dijkstra; flows both directions.
Evidence: p2_paths.log before/after, flow tables, RTT. Explain 30 ms vs 35 ms, then 60 ms vs 35 ms after s2-s3 -> 40 ms.

## Part 3  Congestion-aware
Design: port-stats every 2 s, util = dTx*8/(dt*bw), util>0.7 -> cost x10, new flows only, idle timeout 10 s.
Scenario: UDP h2->h3 1.8M; new flow h1->h3. Table static vs aware: path, RTT, TCP Mbps (p3_*.json).
Limitations: existing flows not rerouted; polling lag; possible oscillation/herding; link bw taken from config.
