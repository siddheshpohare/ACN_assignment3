# RUNBOOK (WSL2 Ubuntu) - run everything from the A3 folder

## 0. Setup (once)
    bash setup_env.sh && bash check_env.sh
If check_env says "no openvswitch kernel module" (common on WSL2), put `A3_DATAPATH=user`
after every `sudo` below, e.g. `sudo A3_DATAPATH=user python3 ...`.
After a crash: `sudo mn -c` and `sudo service openvswitch-switch restart`.

## Part 1  (restart the controller between the two modes)
first this source ~/ryu-venv/bin/activate
T1: source ~/ryu-venv/bin/activate && ryu-manager --ofp-tcp-listen-port 6633 part1/reactive_controller.py
T2: sudo python3 part1/run_experiment.py reactive
    (Ctrl+C T1)  then same with proactive_controller.py  /  `proactive`
Evidence: results/p1_*.json, p1_*_flows_*.txt.   Manual: `sudo ovs-ofctl -O OpenFlow13 dump-flows s1`

## Part 2
T1: ryu-manager --observe-links --ofp-tcp-listen-port 6633 part2/part2_controller.py
T2: sudo python3 part2/run_experiment.py
Evidence: results/p2_result.json, p2_flows_before/after.txt, p2_paths.log
Bandwidth metric (optional): A3_METRIC=bw ryu-manager ...   (expect same path s1-s2-s3)

## Part 3  (static baseline = Part 2 controller)
T1: ryu-manager --observe-links --ofp-tcp-listen-port 6633 part2/part2_controller.py
T2: sudo python3 part3/run_scenario.py static
T1: Ctrl+C, then: ryu-manager --observe-links --ofp-tcp-listen-port 6633 part3/part3_controller.py
T2: sudo python3 part3/run_scenario.py aware
Evidence: results/p3_static.json, p3_aware.json, p3_*_flows_*.txt, p3_util.log, p3_paths.log

## Manual play (any part)
T2: sudo python3 topo/p3_topo.py     -> mininet> h1 ping -c3 h3 ; h1 iperf h3 ; sh ovs-ofctl -O OpenFlow13 dump-flows s1

## Packaging
cd .. && zip -r <entry1>_<entry2>_A3.zip A3 -x "A3/__pycache__/*" "*/__pycache__/*"
(put report PDF inside A3/report/ first)   -> upload AND press Submit.
