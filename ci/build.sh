#!/usr/bin/env bash
# Build the apollo kernel (Redmi K30S Ultra / Mi 10T / Mi 10T Pro, Android R)
# from the pristine MiCode cmi-r-oss source.
#
# Used by .github/workflows/build-apollo.yml. It can also be run locally from
# the top of the kernel tree:
#   CLANG_DIR=/path/to/sdclang-10.0.6 GCC_DIR=/path/to/aarch64-linux-android-4.9 ci/build.sh
#
# Required environment:
#   CLANG_DIR  Snapdragon LLVM 10.0.6 for Android NDK (bin/clang). The stock
#              kernel reports "clang version 10.0.6 for Android NDK"; using the
#              same compiler keeps the modversions CRCs equal to the stock
#              kernel, so the stock vendor modules (audio, WLAN, ...) still load.
#   GCC_DIR    AOSP aarch64-linux-android-4.9. Only its binutils are used
#              (the Makefile passes -no-integrated-as and uses $(CROSS_COMPILE)ld).
# Optional environment:
#   OUT_DIR    build directory (default: out)
#   JOBS       parallel jobs (default: nproc)
#   LOG        log file the build output is appended to (default: kernel_build.log)
set -eo pipefail

: "${CLANG_DIR:?set CLANG_DIR to the SDClang 10.0.6 directory}"
: "${GCC_DIR:?set GCC_DIR to the aarch64-linux-android-4.9 directory}"
OUT_DIR=${OUT_DIR:-out}
JOBS=${JOBS:-$(nproc)}
LOG=${LOG:-kernel_build.log}

DEFCONFIG=vendor/apollo_user_defconfig
# apollo uses the DxO camera stack. The camera techpack Makefiles include
# $(srctree)/techpack/camera/..., and techpack/Kbuild only builds a directory
# literally named "camera", so Xiaomi's build creates this symlink. Without it
# the kernel builds fine but has no camera driver at all.
CAMERA_TECHPACK=camera-dxo
# Stock kernel release is 4.19.113-perf-g7baaea80f0e6 ("-perf" comes from
# CONFIG_LOCALVERSION). scripts/setlocalversion prints .scmversion verbatim.
SCMVERSION=-g7baaea80f0e6

log() { echo "$*" | tee -a "$LOG"; }

[ -f arch/arm64/configs/$DEFCONFIG ] || { log "run ci/build.sh from the top of the kernel tree"; exit 1; }

log "===== PREPARE ====="
ln -sfn "$CAMERA_TECHPACK" techpack/camera
log "techpack/camera -> $(readlink techpack/camera)"
echo "$SCMVERSION" > .scmversion
log ".scmversion: $(cat .scmversion)"

export ARCH=arm64
export SUBARCH=arm64
export PATH="$CLANG_DIR/bin:$GCC_DIR/bin:$PATH"
CROSS_COMPILE="$GCC_DIR/bin/aarch64-linux-android-"

# CC=clang on the command line replaces the Makefile default
# "python scripts/gcc-wrapper.py $(REAL_CC)": that wrapper is Python 2 only and
# turns every compiler warning into a hard error.
# CLANG_TRIPLE: SDClang defaults to an *-linux-android target, which the
# Makefile rejects (scripts/clang-android.sh).
# HOSTCFLAGS=-fcommon: host gcc >= 10 defaults to -fno-common, which breaks
# linking scripts/dtc (yylloc is defined in two objects in 4.19.113).
MAKE_ARGS=(
  O="$OUT_DIR"
  ARCH=arm64
  SUBARCH=arm64
  CC=clang
  CLANG_TRIPLE=aarch64-linux-gnu-
  CROSS_COMPILE="$CROSS_COMPILE"
  HOSTCFLAGS=-fcommon
)

{
  echo "===== TOOLCHAIN ====="
  clang --version | head -n 1
  "${CROSS_COMPILE}ld" --version | head -n 1
  "${CROSS_COMPILE}as" --version | head -n 1
  gcc --version | head -n 1
} 2>&1 | tee -a "$LOG"

log "===== DEFCONFIG ($DEFCONFIG) ====="
make "${MAKE_ARGS[@]}" "$DEFCONFIG" 2>&1 | tee -a "$LOG"

# Options that are on in the stock kernel but not in apollo_user_defconfig:
#   ZRAM_WRITEBACK        zram backing device (MIUI memory extension)
#   LAST_TOUCH_EVENTS     adds input_dev.touch_events (stock layout)
#   MIHW,
#   PACKAGE_RUNTIME_INFO  add task_struct.pkg / user_struct.pkg (stock
#                         layout); the Kconfig entries come from
#                         patches/0001, no code uses the fields here
# The other stock-only options (MIGT, MILLET, RTMM, ...) are Xiaomi
# drivers that are not part of the open source release.
STOCK_OPTS="ZRAM_WRITEBACK LAST_TOUCH_EVENTS MIHW PACKAGE_RUNTIME_INFO"
log "===== ALIGN CONFIG WITH STOCK ====="
# shellcheck disable=SC2046
scripts/config --file "$OUT_DIR/.config" $(printf -- '-e %s ' $STOCK_OPTS)
make "${MAKE_ARGS[@]}" olddefconfig 2>&1 | tee -a "$LOG"
for opt in $STOCK_OPTS; do
  grep -q "^CONFIG_$opt=y" "$OUT_DIR/.config" || {
    log "CONFIG_$opt did not stick (MIHW/PACKAGE_RUNTIME_INFO need patches/*.patch applied first)"
    exit 1
  }
done

log "===== BUILD (make -j$JOBS) ====="
make -j"$JOBS" "${MAKE_ARGS[@]}" 2>&1 | tee -a "$LOG"

log "===== BUILD DONE ====="
log "kernel.release: $(cat "$OUT_DIR/include/config/kernel.release")"
ls -l "$OUT_DIR/arch/arm64/boot/Image" | tee -a "$LOG"
sha256sum "$OUT_DIR/arch/arm64/boot/Image" | tee -a "$LOG"
# grep -a reads the binary directly (strings | grep -m1 would die of SIGPIPE
# under pipefail).
LC_ALL=C grep -a -o -m1 'Linux version [[:print:]]*' "$OUT_DIR/arch/arm64/boot/Image" | tee -a "$LOG"
