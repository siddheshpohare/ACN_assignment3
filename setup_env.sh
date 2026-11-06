#!/usr/bin/env bash
# One-time setup for WSL2 / Ubuntu.  Run:  bash setup_env.sh && bash check_env.sh
# Installs Mininet, Open vSwitch, iperf (apt) and Ryu + networkx in ~/ryu-venv.
# Ryu 4.34 needs Python 3.9 (it does not build on 3.10+): installed via uv, no PPA needed.
set -e
sudo apt update
sudo apt install -y mininet openvswitch-switch iperf python3-pip python3-venv tcpdump net-tools
sudo service openvswitch-switch start || true

# Ryu 4.34 cannot build on Python >= 3.10, so give it its own Python 3.9 via uv.
python3 -m venv ~/uvtool && ~/uvtool/bin/pip install -q uv
rm -rf ~/ryu-venv
~/uvtool/bin/uv venv --python 3.9 ~/ryu-venv
~/uvtool/bin/uv pip install --python ~/ryu-venv/bin/python "setuptools<58" wheel
# --no-build-isolation makes the old setuptools actually get used; pin ryu==4.34.
~/uvtool/bin/uv pip install --python ~/ryu-venv/bin/python --no-build-isolation \
    "eventlet==0.30.2" "networkx<3" "ryu==4.34"
~/ryu-venv/bin/ryu-manager --version

echo
echo "Done. Activate Ryu with:  source ~/ryu-venv/bin/activate"
echo "Next: bash check_env.sh"