# COL7524 Assignment 3: Software Defined Networking (SDN)

This repository implements, tests, and evaluates OpenFlow 1.3-based Software-Defined Networking architectures using Mininet and the Ryu SDN Controller.

---

## Architecture Overview

The project is structured into three progressive architectural parts:

```
                            +--------------------------+
                            |      Ryu Controller      |
                            |  (OpenFlow 1.3 / TCP:6633)|
                            +-------------+------------+
                                          |
                      OpenFlow Control Plane (Southbound API)
                                          |
          +-------------------------------+-------------------------------+
          |                               |                               |
       [Part 1]                        [Part 2]                        [Part 3]
  Reactive vs Proactive          Delay-based Dijkstra           Congestion-Aware Routing
  - Dynamic Flow Learning        - Global Topology Graph        - Port Statistics Polling
  - Static Pre-installed Rules   - Configurable Link Metrics    - Utilization Threshold (0.7)
  - Packet-In Analysis           - Dynamic Link Updates         - 10x Penalty Rerouting
```

### 1. Part 1: Reactive vs. Proactive Flow Control
- **Reactive (`part1/reactive_controller.py`)**:
  - Acts as an OpenFlow 1.3 learning switch with a table-miss rule (`priority 0`) forwarding unknown packets to the controller.
  - Dynamically learns host MAC-to-port bindings on switches upon packet arrival.
  - Installs exact-match unicast flow rules with an `idle_timeout` of 30 seconds once the destination port is learned.
  - Measures controller overhead via `Packet-In` event frequency.
- **Proactive (`part1/proactive_controller.py`)**:
  - Pre-populates all necessary forwarding rules into switch flow tables during the initial switch connection handshake (`EventOFPSwitchFeatures`).
  - No table-miss rule: unknown packets are dropped, producing 0 `Packet-In` messages to the controller.
  - Maps ports based on topology knowledge (`PORT_MAP` matching `topo/p1_topo.py`).
- **Topology (`topo/p1_topo.py`)**:
  - Two switches (`s1`, `s2`) interconnected via a 10 Mbps, 5 ms delay link.
  - Hosts `h1`, `h2`, `h3` attached to `s1`; hosts `h4`, `h5` attached to `s2`.

### 2. Part 2: Delay-Based Dijkstra Shortest Path Routing
- **Controller (`part2/part2_controller.py` & `common/sdn_base.py`)**:
  - Utilizes Ryu's LLDP topology discovery (`--observe-links`) to construct a dynamic inter-switch graph.
  - Prevents packet storms via loop-free edge-port broadcast flooding.
  - Implements Dijkstra's algorithm to compute shortest paths based on link delays defined in `config/link_metrics.json`.
  - Installs symmetric bidirectional flow rules across all switches along the calculated path.
  - Supports alternative metrics (e.g., bandwidth via `A3_METRIC=bw`, setting link cost = `100 / bandwidth`).
- **Topology (`topo/p3_topo.py`)**:
  - 4-switch ring (`s1`-`s2`-`s3`-`s4`) with 4 attached hosts (`h1` on `s1`, `h2` on `s2`, `h3` on `s3`, `h4` on `s4`).
  - Ring link parameters:
    - `s1 <-> s2`: 2 Mbps, 20 ms
    - `s2 <-> s3`: 2 Mbps, 10 ms
    - `s3 <-> s4`: 1 Mbps, 20 ms
    - `s4 <-> s1`: 1 Mbps, 15 ms
  - Default route from `h1` to `h3`:
    - Upper path (`s1 -> s2 -> s3`): $20 + 10 = 30\text{ ms}$ (Selected)
    - Lower path (`s1 -> s4 -> s3`): $15 + 20 = 35\text{ ms}$
  - Dynamic link change test:
    - When `s2 <-> s3` delay increases to $40\text{ ms}$, upper path becomes $20 + 40 = 60\text{ ms}$.
    - Path flips to lower path (`s1 -> s4 -> s3` at $35\text{ ms}$).

### 3. Part 3: Dynamic Congestion-Aware Traffic Engineering
- **Controller (`part3/part3_controller.py`)**:
  - Periodically polls switch port statistics every 2 seconds (`OFPPortStatsRequest`).
  - Computes directional link utilization:
    $$\text{Utilization} = \frac{\Delta \text{tx\_bytes} \times 8}{\Delta t \times \text{link\_bandwidth}}$$
  - When link utilization exceeds 70% (`A3_UTIL_THRESHOLD=0.7`), the link cost is multiplied by a penalty factor of 10 (`A3_PENALTY=10`).
  - Dynamic Rerouting:
    - Background UDP flow (`h2 -> h3`) saturates link `s2 -> s3` at 1.8 Mbps (90% utilization).
    - New traffic from `h1 -> h3` dynamically avoids `s2 -> s3` and is routed via `s1 -> s4 -> s3`.
    - When congestion clears, cost reverts to base value.

---

## Directory Structure

```
A3/
├── common/
│   ├── mn_utils.py               # Mininet test helpers (dump_flows, ping_rtts, iperf)
│   └── sdn_base.py               # Base Ryu controller (Dijkstra, LLDP graph, edge flood)
├── config/
│   └── link_metrics.json         # Link delays and capacities for p3_topo
├── part1/
│   ├── reactive_controller.py    # Reactive learning switch
│   ├── proactive_controller.py   # Proactive pre-installed flow controller
│   └── run_experiment.py         # Automated benchmark for Part 1
├── part2/
│   ├── part2_controller.py       # Delay / metric-based path selection controller
│   └── run_experiment.py         # Automated path flip & ping evaluation for Part 2
├── part3/
│   ├── part3_controller.py       # Congestion-aware dynamic controller
│   └── run_scenario.py           # Congestion test scenario (UDP background + TCP test)
├── topo/
│   ├── p1_topo.py                # 2-switch, 5-host linear topology
│   └── p3_topo.py                # 4-switch, 4-host ring topology
├── results/
│   └── architecture_verification.json # Stored verification and benchmark results
├── test_architecture.py          # Standalone architectural verification suite
├── check_env.sh                  # Environment sanity check script
├── setup_env.sh                  # One-time package installation script
├── RUNBOOK.md                    # Quick command execution reference
└── README.md                     # Complete architecture documentation
```

---

## Architectural Verification & Results

An end-to-end architecture verification test suite was executed across all components:
- File: `test_architecture.py`
- Result Output: `results/architecture_verification.json`

### Verification Summary

| Test Case | Target Component | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Config Integrity** | `config/link_metrics.json` | Valid JSON, 4 ring links with `bw` & `delay` | Correct schema & metrics | **PASSED** |
| **Part 1 Proactive** | Switch Port Mapping | `s1` (h1:1, h2:2, h3:3, s2:4); `s2` (h4:1, h5:2, s1:3) | Exact match | **PASSED** |
| **Part 1 Reactive** | Dynamic MAC Learning | Unicast flow installed only after destination learned | Exact match | **PASSED** |
| **Part 2 Default** | Delay Shortest Path | Path `[s1, s2, s3]`, Total Delay: 30.0 ms | `[1, 2, 3]` (30.0 ms) | **PASSED** |
| **Part 2 Link Change** | Path Failover / Flip | Path flips to `[s1, s4, s3]`, Total Delay: 35.0 ms | `[1, 4, 3]` (35.0 ms) | **PASSED** |
| **Part 2 Bandwidth** | Inverse BW Metric | Path `[s1, s2, s3]`, Cost: 100.0 | `[1, 2, 3]` (100.0) | **PASSED** |
| **Part 2 Flows** | Bidirectional Flow Rules | Symmetric forward & reverse port matches | Validated | **PASSED** |
| **Part 3 Congestion** | Dynamic Rerouting | Util > 0.7 triggers 10x penalty; Path flips to `[s1, s4, s3]` | `[1, 4, 3]` (35.0 ms) | **PASSED** |
| **Part 3 Recovery** | Metric Normalization | Util drops; Path reverts to `[s1, s2, s3]` | `[1, 2, 3]` (30.0 ms) | **PASSED** |

---

## Environment Setup & Running Live Mininet Experiments

### Prerequisites
Mininet and Open vSwitch require administrative privileges (`sudo`).

To install all dependencies:
```bash
bash setup_env.sh
bash check_env.sh
```

> [!NOTE]
> On WSL2 or modern distributions (Ubuntu 24.04+), Ryu requires Python 3.8 or 3.9 (e.g. from the deadsnakes PPA) because Python 3.12 removes `asyncore` and `imp`. `setup_env.sh` automatically configures a dedicated virtual environment in `~/ryu-venv`.
>
> If running on WSL2 without the openvswitch kernel module, add `A3_DATAPATH=user` to all Mininet commands (e.g., `sudo A3_DATAPATH=user python3 ...`).

---

### Step-by-Step Experiment Execution

#### Part 1: Reactive vs. Proactive Flow Installation
1. **Reactive Mode**:
   - Terminal 1:
     ```bash
     source ~/ryu-venv/bin/activate
     ryu-manager --ofp-tcp-listen-port 6633 part1/reactive_controller.py
     ```
   - Terminal 2:
     ```bash
     sudo python3 part1/run_experiment.py reactive
     ```
   - Stop controller (Ctrl+C).

2. **Proactive Mode**:
   - Terminal 1:
     ```bash
     source ~/ryu-venv/bin/activate
     ryu-manager --ofp-tcp-listen-port 6633 part1/proactive_controller.py
     ```
   - Terminal 2:
     ```bash
     sudo python3 part1/run_experiment.py proactive
     ```
   - *Outputs stored in:* `results/p1_reactive.json`, `results/p1_proactive.json`, and flow dumps.

---

#### Part 2: Delay-Based Path Selection
1. Terminal 1 (Start Controller with Link Discovery):
   ```bash
   source ~/ryu-venv/bin/activate
   ryu-manager --observe-links --ofp-tcp-listen-port 6633 part2/part2_controller.py
   ```
2. Terminal 2 (Run Experiment):
   ```bash
   sudo python3 part2/run_experiment.py
   ```
   - *Outputs stored in:* `results/p2_result.json`, `results/p2_paths.log`, `results/p2_flows_before.txt`, and `results/p2_flows_after.txt`.

---

#### Part 3: Congestion-Aware Dynamic Routing
1. **Static Baseline (Part 2 Controller under load)**:
   - Terminal 1:
     ```bash
     source ~/ryu-venv/bin/activate
     ryu-manager --observe-links --ofp-tcp-listen-port 6633 part2/part2_controller.py
     ```
   - Terminal 2:
     ```bash
     sudo python3 part3/run_scenario.py static
     ```
   - Stop controller (Ctrl+C).

2. **Congestion-Aware Mode (Part 3 Controller under load)**:
   - Terminal 1:
     ```bash
     source ~/ryu-venv/bin/activate
     ryu-manager --observe-links --ofp-tcp-listen-port 6633 part3/part3_controller.py
     ```
   - Terminal 2:
     ```bash
     sudo python3 part3/run_scenario.py aware
     ```
   - *Outputs stored in:* `results/p3_static.json`, `results/p3_aware.json`, `results/p3_util.log`, and `results/p3_paths.log`.

---

### Clean Up After Execution
If an experiment terminates unexpectedly:
```bash
sudo mn -c
sudo service openvswitch-switch restart
```
