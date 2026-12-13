# apollo（Redmi K30S Ultra / Mi 10T / Mi 10T Pro）Android R 内核自编译总结

做法沿用 `kygowl77/atom-kernel`：源码保持官方原样，所有 CI 逻辑放在 `.github/workflows/` 和 `ci/`，
源码修复放 `patches/`，每次编译把日志写回 `ci-logs` 分支。这一阶段只做"能编译"，KernelSU 之后再集成。

## 1. 结果

| 项目 | 状态 |
|---|---|
| 编译 | ✅ CI run [49164994941](https://github.com/kygowl77/Xiaomi_Kernel_OpenSource/actions/runs/49164994941) 通过，`make` 用时约 14 分钟（4 核 runner） |
| 源码补丁 | 不需要，`cmi-r-oss` 原样编译通过；日志里的 21 条 warning 全是 Kconfig 和宿主机工具（OpenSSL 3 弃用接口），内核代码本身没有编译警告 |
| 本地复现 | 同一个 `ci/build.sh` 在本地编出的 `.config`、`Module.symvers` 与 CI 完全一致 |
| 内核版本号 | `4.19.113-perf-g7baaea80f0e6`，与原厂一致 |
| 编译器 | `clang version 10.0.6 for Android NDK`，与原厂一致 |
| vendor 模块 ABI | ⚠️ `module_layout` 与原厂不同，原厂 `/vendor/lib/modules` 里的模块预计全部无法加载（见第 5 节） |
| 真机 | 未测试 |

## 2. 原厂内核信息（来自 `apollo-r-kernel-unpack`，release `android-r-original`）

| 项目 | 内容 |
|---|---|
| boot.img | header v2，page 4096，分区大小 128 MiB，Android 11，安全补丁 2021-10 |
| kernel | **未压缩** arm64 `Image`，50,587,660 字节（`CONFIG_BUILD_ARM64_UNCOMPRESSED_KERNEL=y`） |
| dtb | boot.img 里单独的 dtb 段，1,582,954 字节；源码里没有 kona 的 dts，只能用原厂 dtb / dtbo |
| 版本字符串 | `Linux version 4.19.113-perf-g7baaea80f0e6 (builder@m1-xm-ota-bd149.bj.idc.xiaomi.com) (clang version 10.0.6 for Android NDK) #1 SMP PREEMPT Sun Oct 24 20:15:20 CST 2021` |
| 内置配置 | `IKCFG_ST` 提取，存为 `ci/stock.config` |
| 导出符号 | 12416 个导出符号及 CRC，存为 `ci/stock_export_crcs.txt`（提取方法见第 5.1 节） |
| 相关配置 | `MODVERSIONS=y`，`MODULE_SIG=y` 但 `MODULE_SIG_FORCE` 未开（签名不对只会 taint，不拒绝加载），`KALLSYMS_ALL=y`，`KPROBES` 未开 |

## 3. 编译配置和原因

| 项目 | 做法 | 原因 |
|---|---|---|
| 编译器 | Snapdragon LLVM 10.0.6 for Android NDK（`morosakubek2/clang-snapdragon`，固定 commit `f697688b`） | 原厂 `/proc/version` 和 `.config` 都写的是 `clang version 10.0.6 for Android NDK`，这是高通 SDClang 的版本格式。atom 的经验是编译器不同会改变 modversions CRC |
| binutils | AOSP `aarch64-linux-android-4.9`（LineageOS 的 GitHub 镜像，固定 commit `be79a1c2`） | Makefile 用 `-no-integrated-as` 和 `$(CROSS_COMPILE)ld` |
| `CC=clang` | 命令行覆盖 | Makefile 默认 `CC = python scripts/gcc-wrapper.py $(REAL_CC)`，这个脚本是 Python 2 语法，并且把任何警告都当错误 |
| `CLANG_TRIPLE=aarch64-linux-gnu-` | 必须 | SDClang 默认目标是 `*-linux-android`，`scripts/clang-android.sh` 检测到会直接报错 |
| `HOSTCFLAGS=-fcommon` | 必须 | 4.19.113 的 `scripts/dtc` 在两个文件里定义了 `yylloc`，gcc 10 以后默认 `-fno-common` 会链接失败 |
| `techpack/camera -> camera-dxo` | `ci/build.sh` 建软链 | 相机 techpack 有 `camera-dxo`/`camera-nonedxo`/`camera-cas` 三份，`techpack/Kbuild` 只编译名为 `camera` 的目录。不建软链也能编译通过，但内核里就没有相机驱动。用原厂 `Image` 里的日志字符串判断：`camera-dxo` 独有的字符串原厂有；`camera-nonedxo`（Lc898128 OIS）独有的 51 条只命中 2 条通用字符串（如 `download failed`）；`camera-cas`（Sem1215 OIS）独有的 20 条一条都没有 |
| `.scmversion` | `-g7baaea80f0e6` | 让 `uname -r` 和原厂一致。开了 `MODVERSIONS` 时版本号不一致本身不会导致模块加载失败 |
| defconfig | `vendor/apollo_user_defconfig`，再打开 `ZRAM_WRITEBACK`、`LAST_TOUCH_EVENTS` | 这两项原厂是 y、defconfig 没开。`ZRAM_WRITEBACK` 是 MIUI 内存扩展要用的 zram 回写；`LAST_TOUCH_EVENTS` 只有 Kconfig 项，没有代码使用 |
| 依赖 | `libncurses5`（没有就把 `libtinfo.so.6` 链接成 `.so.5`） | SDClang 10 依赖 `libtinfo.so.5` |

## 4. 与原厂的已知差异

### 4.1 配置（每次编译日志里的 `CONFIG DIFF VS STOCK`）
对齐后还剩 9 项，全是开源包里没有源码的小米私有功能，Kconfig 里根本没有这些选项：
`KTRACE`、`MIGT`、`MIGT_KGSL`、`MIHW`、`MILLET`、`MIUI_ZRAM_MEMORY_TRACKING`、`MI_RECLAIM`、`PACKAGE_RUNTIME_INFO`、`RTMM`。

### 4.2 Image 大小（44,285,964 vs 50,587,660 字节）
代码段一样大（`_etext` 都在 `0xffffff8009600000`），差别全在只读数据段：
- 原厂内置了 7 份 UFS 固件升级（FFU）镜像，约 5.5 MB：`MICRON_256GB_0102`、`WDC_256GB_1088`、`WDC_128GB_1088`、`WDC_128GB_1082`、`SS_512GB_P07`、`SS_128GB_P09`、`SS_256GB_P09`。开源包剥离了。没有它们只是不会在开机时升级 UFS 固件。
- 原厂有 2.5 MB 的 `rtic_mp`，由高通不公开的 MPGen 工具生成（`scripts/link-vmlinux.sh` 里 `RTIC_MPGEN` 不设就跳过）。

## 5. vendor 模块 ABI（最需要注意的问题）

### 5.1 检查方法
- 原厂 `Image` 用 vmlinux-to-elf 的 kallsyms-finder 恢复出符号表，得到 `__start___ksymtab*` / `__start___kcrctab*`。
- 4.19 的 arm64 开了 `HAVE_ARCH_PREL32_RELOCATIONS`，`__ksymtab` 每项是两个相对偏移，不用处理重定位，直接按文件偏移读出符号名；`__kcrctab` 每项一个 u32 CRC，顺序和 `__ksymtab` 一致。
- 共 12416 个导出符号。抽查 `printk`、`vsnprintf`、`__stack_chk_fail`、`kfree` 和自编译一致，说明提取正确、编译器也对上了。
- 手上没有原厂 vendor 模块，所以 `ci/check_stock_abi.py` 比较全部导出符号（比 atom 只比较 vendor 模块用到的 556 个更严格）。

### 5.2 结果
```
match: 4411, CRC mismatch: 7994, missing in build: 11
module_layout   stock 0xeacc760d  built 0x0e661815  MISMATCH
```
每个模块都引用 `module_layout`，它对不上，`/vendor/lib/modules` 里的模块（kona 上一般是音频 `*_dlkm.ko`、WLAN `qca_cld3_wlan.ko`、`rmnet_*` 等）加载时都会报 `disagrees about version of symbol module_layout`。预计结果：能开机，但 WiFi、声音、移动数据可能不可用。需要真机确认。

### 5.3 原因定位
用 `KBUILD_SYMTYPES=1` 编译，得到每个导出符号展开后依赖的类型。CRC 一致的符号用到的类型都可以认为和原厂相同，剩下的类型里找"覆盖所有不一致符号"的最小集合：
- 7955 / 7982 个不一致的符号都依赖 `struct task_struct` 这一组类型（`thread_info`、`sched_avg`、`ravg`、`sched_entity` 等）。
- 剩下 27 个依赖 `struct devfreq_dev_status`。

也就是说，原厂内核的 `task_struct`（以及 devfreq）里有开源包剥离掉的小米私有字段。佐证：
- `include/linux/sched.h` 里留着 `is_critical_task()` 的声明，但 `task_struct` 里没有 `critical_task` 字段。
- 原厂导出、开源版没有的 11 个符号里有 `init_task_runtime_info`、`update_task_runtime_info`、`init_package_runtime_info`、`package_runtime_monitor`、`mi_uid_type`，属于 `PACKAGE_RUNTIME_INFO` / `MIGT`。
- 小米后来的 sm8250 源码（`munch-s-oss` 原始版本，备份在 `HyperLYP/micode_kernel_backup`）里 `task_struct` 有 `ravg.proc_load`、`critical_task`、`struct package_runtime_info pkg`，`user_struct` 也有 `pkg`。

本地试过把 munch-s-oss（2022-08，4.19.157）的这些字段按原位置加到 `cmi-r-oss`，`module_layout` 仍然对不上。原厂是 2021-10 的版本，私有结构体的内容和 2022 年的不一样，不能直接照搬。

### 5.4 后续可选方向
1. 先刷机看实际情况：能否开机、`dmesg | grep -i "disagrees about version"`、哪些功能不可用。
2. 还原原厂结构体：参照 atom 第 5.3 节的方法，反汇编原厂 `Image` 确定 `task_struct` 等结构体里各字段的偏移，补齐私有字段，直到 `module_layout` 和 vendor 模块用到的符号 CRC 一致。用 `KBUILD_SYMTYPES` + 单个目标文件可以在几秒内验证一次 CRC。
3. 拿到 vendor 分区里的模块后，可以像 atom 一样只比较模块真正用到的符号，范围会小很多。

## 6. 刷机

```
./magiskboot unpack boot.img        # 原厂 boot.img（android-r-original）
cp /path/to/Image kernel            # 只替换 kernel；原厂就是未压缩 Image，repack 保持原格式
./magiskboot repack boot.img new-boot.img
```
- 只替换 `kernel`，dtb 用原厂的（源码里没有 kona 的 dts），dtbo 分区不动。
- 刷前确认能进 fastboot 回刷原厂 boot。
- 刷后用 `cat /proc/version` 核对编译时间（CI 的版本字符串是 `runner@...`、UTC 时间）。

## 7. 本地复现

```
CLANG_DIR=/path/to/sdclang-10.0.6 GCC_DIR=/path/to/aarch64-linux-android-4.9 ci/build.sh
python3 ci/compare_config.py out/.config ci/stock.config
python3 ci/check_stock_abi.py out/Module.symvers ci/stock_export_crcs.txt out/abi_report.txt
```
宿主机需要 `bc bison flex libssl-dev cpio xz`、`openssl` 命令行（生成模块签名密钥）和 `libtinfo.so.5`。

## 8. KernelSU 集成前已知的情况
- 原厂已开 `KALLSYMS_ALL=y`（atom 需要额外打开，这里不用）。
- `KPROBES` 没开，和 atom 一样走 manual hook。
- 加 KSU 前后都看 `STOCK KERNEL ABI CHECK`，确认 KSU 改动没有让 CRC 变得更差。
