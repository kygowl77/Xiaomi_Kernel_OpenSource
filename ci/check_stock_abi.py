#!/usr/bin/env python3
"""Compare the built kernel's exported symbol CRCs (out/Module.symvers) with
the CRCs exported by the stock apollo kernel (ci/stock_export_crcs.txt).

ci/stock_export_crcs.txt was recovered from the stock Image: kallsyms gives
__start___ksymtab* / __start___kcrctab*, the ksymtab entries are PREL32
(CONFIG_HAVE_ARCH_PREL32_RELOCATIONS=y) so the names can be read straight
from the file, and __kcrctab* holds one u32 CRC per entry in the same order.

With CONFIG_MODVERSIONS=y the kernel refuses to load a vendor module if any
CRC recorded in the module differs from the running kernel ("disagrees about
version of symbol ..."). We do not have the vendor modules here, so every
exported symbol is compared. module_layout is listed first: every module
references it, so if it differs no stock vendor module can be loaded.

The script never fails the build; it only prints a report. A full list is
written to the file given as the third argument (default: abi_report.txt).
"""
import os
import sys

symvers_path = sys.argv[1] if len(sys.argv) > 1 else "out/Module.symvers"
stock_path = sys.argv[2] if len(sys.argv) > 2 else "ci/stock_export_crcs.txt"
report_path = sys.argv[3] if len(sys.argv) > 3 else "abi_report.txt"

# Symbols almost every vendor module uses.
KEY_SYMBOLS = ["module_layout", "printk", "__stack_chk_fail", "kfree",
               "__kmalloc", "kmem_cache_alloc", "kmalloc_caches",
               "platform_driver_unregister", "__platform_driver_register",
               "of_find_property", "mutex_lock", "_dev_err",
               "wake_up_process", "sched_setscheduler", "__alloc_pages_nodemask",
               "input_register_device", "kobject_uevent_env",
               "power_supply_get_property", "backlight_device_register"]
SHOW = 150

print("===== STOCK KERNEL ABI CHECK =====")
if not os.path.exists(symvers_path):
    print("%s not found, skipping" % symvers_path)
    print("===== END STOCK KERNEL ABI CHECK =====")
    sys.exit(0)

built = {}
with open(symvers_path) as f:
    for line in f:
        parts = line.rstrip("\n").split("\t")
        if len(parts) >= 2:
            built[parts[1]] = int(parts[0], 16)

stock = {}
with open(stock_path) as f:
    for line in f:
        if not line.strip() or line.startswith("#"):
            continue
        crc, sym = line.split("\t")[:2]
        stock[sym] = int(crc, 16)

match, mismatch, missing = [], [], []
for sym in sorted(stock):
    if sym not in built:
        missing.append(sym)
    elif built[sym] != stock[sym]:
        mismatch.append(sym)
    else:
        match.append(sym)
extra = sorted(s for s in built if s not in stock)

print("stock exports: %d, built exports: %d" % (len(stock), len(built)))
print("match: %d, CRC mismatch: %d, missing in build: %d, only in build: %d"
      % (len(match), len(mismatch), len(missing), len(extra)))
print("-- key symbols")
for sym in KEY_SYMBOLS:
    if sym not in stock:
        continue
    got = built.get(sym)
    state = "MISSING" if got is None else ("ok" if got == stock[sym] else "MISMATCH")
    print("  %-28s stock 0x%08x built %s  %s"
          % (sym, stock[sym], "-" if got is None else "0x%08x" % got, state))

lines = []
for sym in mismatch:
    lines.append("MISMATCH %s stock 0x%08x built 0x%08x" % (sym, stock[sym], built[sym]))
for sym in missing:
    lines.append("MISSING  %s (exported by stock, not by this build)" % sym)
for sym in extra:
    lines.append("EXTRA    %s (exported only by this build)" % sym)
with open(report_path, "w") as f:
    f.write("\n".join(lines) + "\n")

if missing:
    print("-- missing in build (%d)" % len(missing))
    for sym in missing:
        print("  " + sym)
if mismatch:
    print("-- first %d of %d CRC mismatches (full list: %s)" % (min(SHOW, len(mismatch)), len(mismatch), report_path))
    for sym in mismatch[:SHOW]:
        print("  %s stock 0x%08x built 0x%08x" % (sym, stock[sym], built[sym]))

if not mismatch and not missing:
    print("RESULT: all exported symbol CRCs match the stock kernel")
elif "module_layout" in mismatch:
    print("RESULT: module_layout differs from stock -> stock vendor modules "
          "(/vendor/lib/modules) will NOT load on this kernel")
else:
    print("RESULT: %d CRC mismatch(es), %d missing; vendor modules using "
          "those symbols will not load" % (len(mismatch), len(missing)))
print("===== END STOCK KERNEL ABI CHECK =====")
