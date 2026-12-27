#!/usr/bin/env bash
set -euo pipefail

echo "Host: $(hostname)"
echo "Uptime: $(uptime)"
df -h .
