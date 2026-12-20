#!/bin/bash
# Double-click to remove the TaskFlow widgets. Cloud tasks are not touched.
cd "$(dirname "$0")/macos" && /usr/bin/python3 install.py --uninstall "$@"
read -n 1 -s -r -p "Press any key to close."
