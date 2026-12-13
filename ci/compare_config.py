#!/usr/bin/env python3
"""Print the differences between the built .config and the stock apollo
kernel config (ci/stock.config, extracted from the stock Image).
Never fails the build."""
import os
import re
import sys

built_path = sys.argv[1] if len(sys.argv) > 1 else "out/.config"
stock_path = sys.argv[2] if len(sys.argv) > 2 else "ci/stock.config"


def load(path):
    values = {}
    with open(path) as f:
        for line in f:
            line = line.rstrip("\n")
            m = re.match(r"^(CONFIG_\w+)=(.*)$", line)
            if m:
                values[m.group(1)] = m.group(2)
                continue
            m = re.match(r"^# (CONFIG_\w+) is not set$", line)
            if m:
                values[m.group(1)] = "n"
    return values


print("===== CONFIG DIFF VS STOCK =====")
if not os.path.exists(built_path):
    print("%s not found, skipping" % built_path)
else:
    stock = load(stock_path)
    built = load(built_path)
    diffs = []
    for key in sorted(set(stock) | set(built)):
        # A symbol missing from one side counts as "n" (not set).
        if stock.get(key, "n") != built.get(key, "n"):
            diffs.append((key, stock.get(key, "(absent)"), built.get(key, "(absent)")))
    print("%d difference(s); '(absent)' = symbol does not exist in that Kconfig tree" % len(diffs))
    for key, s, b in diffs:
        print("  %-45s stock=%-12s built=%s" % (key, s, b))
print("===== END CONFIG DIFF VS STOCK =====")
