#!/bin/bash
# Double-click to install the TaskFlow widgets for this Mac user.
cd "$(dirname "$0")/macos" && /usr/bin/python3 install.py "$@"
read -n 1 -s -r -p "Press any key to close."
