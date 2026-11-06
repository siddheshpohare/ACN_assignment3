#!/usr/bin/env bash
# Sanity check.  Run:  bash check_env.sh
ok(){ echo "[ OK ] $1"; }; bad(){ echo "[FAIL] $1"; }
for c in mn ovs-vsctl ovs-ofctl iperf tc; do
  command -v $c >/dev/null && ok "$c found" || bad "$c missing"
done
python3 --version
[ -x ~/ryu-venv/bin/ryu-manager ] && ok "ryu-manager in ~/ryu-venv" || bad "ryu-manager missing (run setup_env.sh)"
~/ryu-venv/bin/ryu-manager --version 2>&1 | head -1
sudo service openvswitch-switch start >/dev/null 2>&1
sudo ovs-vsctl show >/dev/null 2>&1 && ok "ovs-vswitchd running" || bad "ovs not running: sudo service openvswitch-switch start"
if sudo modprobe openvswitch 2>/dev/null; then
  ok "kernel datapath available  -> use default (no A3_DATAPATH)"
else
  bad "no openvswitch kernel module (common on WSL2)"
  echo "       -> use userspace datapath: prefix sudo commands with  A3_DATAPATH=user"
fi
echo "Quick Mininet test:  sudo mn --test pingall   (or: sudo A3_DATAPATH=user ... see RUNBOOK.md)"
