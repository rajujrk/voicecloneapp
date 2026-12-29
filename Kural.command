#!/bin/bash
# Double-click to open Kural on a Mac. The first time, it downloads everything it needs.
bash "$(dirname "$0")/kural.sh" "$@" || read -r -p "Kural stopped with an error. Press Return to close."
