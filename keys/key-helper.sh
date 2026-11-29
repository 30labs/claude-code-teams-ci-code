#!/bin/sh
# Prints a fresh key on each call. A team's real helper asks its
# secret store for a short-lived key; this one counts its calls.
calls=/tmp/key-helper-calls
n=$(( $(wc -l < "$calls" 2>/dev/null || echo 0) + 1 ))
date +%s.%N >> "$calls"
echo "lab-key-$n"
