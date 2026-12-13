# apollo（Redmi K30S Ultra / Mi 10T / Mi 10T Pro）Android R 内核自编译总结

做法沿用 `kygowl77/atom-kernel`：源码保持官方原样，所有 CI 逻辑放在 `.github/workflows/` 和 `ci/`，
源码修复放 `patches/`，每次编译把日志写回 `ci-logs` 分支。这一阶段只做"能编译"，KernelSU 之后再集成。

## 1. 结果

| 项目 | 状态 |
|---|---|
| 编译 | ✅ CI run [49164994941](https://github.com/kygowl77/Xiaomi_Kernel_OpenSource/actions/runs/49164994941) 通过，`make` 用时约 14 分钟（4 核 runner） |
| 源码补丁 | `cmi-r-oss` 原样就能编译；`patches/0001` 只为对齐原厂结构体布局（第 5 节）。日志里的 warning 全是 Kconfig 和宿主机工具（OpenSSL 3 弃用接口），内核代码本身没有编译警告 |
| 本地复现 | 同一个 `ci/build.sh` 在本地编出的 `.config`、`Module.symvers` 与 CI 完全一致 |
| 内核版本号 | `4.19.113-perf-g7baaea80f0e6`，与原厂一致 |
| 编译器 | `clang version 10.0.6 for Android NDK`，与原厂一致 |
| vendor 模块 ABI | ✅ 打 0001 后 `module_layout` 与原厂一致，12416 个导出符号里 12346 个 CRC 一致；剩下 59 个是 UFS、power_supply、背光，原厂布局确实不同（第 5.6 节） |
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
对齐后还剩 7 项，全是开源包里没有源码的小米私有功能，Kconfig 里根本没有这些选项：
`KTRACE`、`MIGT`、`MIGT_KGSL`、`MILLET`、`MIUI_ZRAM_MEMORY_TRACKING`、`MI_RECLAIM`、`RTMM`。
（`MIHW`、`PACKAGE_RUNTIME_INFO` 的 Kconfig 项由 `patches/0001` 补上，只用来加结构体字段，没有对应代码。）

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

### 5.2 未对齐时的结果（`cmi-r-oss` 原样）
```
match: 4411, CRC mismatch: 7994, missing in build: 11
module_layout   stock 0xeacc760d  built 0x0e661815  MISMATCH
```
每个模块都引用 `module_layout`，它对不上，`/vendor/lib/modules` 里的模块（kona 上 WiFi 驱动 qcacld 和音频驱动都是 vendor 模块，内核里只有 `CNSS2` 平台部分，没有 audio techpack）加载时都会报 `disagrees about version of symbol module_layout`。

### 5.3 原因定位（symtypes）
用 `KBUILD_SYMTYPES=1` 编译，得到每个导出符号展开后依赖的类型。CRC 一致的符号用到的类型都可以认为和原厂相同，剩下的类型里找"覆盖所有不一致符号"的最小集合。第一轮：7955 / 7982 个不一致的符号都依赖 `struct task_struct` 这一组类型。

### 5.4 反汇编对比 `task_struct`
- 两个内核的代码段完整反汇编（GNU objdump，`-b binary`），56011 个同名函数按指令对齐，比较同一条指令通过 `current`（`mrs xN, sp_el0`）访问的偏移，字段名用自编译内核的 DWARF 对照。
- 结构体大小直接读分配代码：`fork_init`（`task_struct` 原厂 4032 / 自编译 3776）、`uid_cache_init`（`user_struct` 416 / 136）、`init_new_task_load` 里清零 `ravg` 的长度（112 / 104）、`delayacct_init`（`task_delay_info` 120 / 80）、`input_allocate_device`（`input_dev` 1416 / 1408）、`devfreq_add_device`（`devfreq` 1592 / 1576）。
- 新字段的内容看原厂独有的小米函数：`init_task_runtime_info` 清零 3 组 `u64[6]`，`migt_monitor_init` 初始化 migt 子结构，`update_task_runtime_info` 写 `task->pkg` 和 `cred->user->pkg`，`game_vip_task` 等读 `pkg.migt.flag` 的位（掩码 0x78 / 0x7c / 0x100 与 munch 的 `enum MIGT_TASK_TYPE` 一致）。
- 字符串表用 `R_AARCH64_RELATIVE` 重定位还原（原厂 Image 里指针是 0）：`kobject_actions`、`power_supply_attrs`、`power_supply_*_text`。

### 5.5 `patches/0001` 补了什么

| 类型 | 原厂多出的内容 | 定义来源 |
|---|---|---|
| `struct ravg`（在 `task_struct` 里） | `u64 proc_load`，在 `prev_window_cpu` 后面；之后所有字段后移 8 字节（`pid` 0x618→0x620，`comm` 0x7d0→0x7d8） | elish-r-oss |
| `task_struct` 末尾、`user_struct`（`uid` 后） | `struct package_runtime_info pkg`，280 字节（task 里在 0xad8–0xbf0） | munch-s-oss 原始版去掉 `edt`、`front/back_runtime`、`millet_freeze_flag` |
| `struct task_delay_info` | `binder_*`、`mem_sp_*`（+40 字节） | elish / psyche |
| `struct input_dev` | `touch_events` 指针（`LAST_TOUCH_EVENTS`）及相关类型 | psyche-r-oss |
| `struct devfreq` | `flag`、`ea_private`（+16 字节） | munch-s-oss 原始版 |
| `struct mhi_controller` | `need_force_m3`、`force_m3_done` | elish-r-oss |
| `signal.c` / `input.c` / `page_alloc.c` / `kobject_uevent.c` | 原厂多 include 了 `millet.h` / `rtc.h` / `delayacct.h` / `proc_fs.h, rtc.h` | 只影响 genksyms 能看到哪些类型，不改布局 |

排除的猜测：其他小米源码里有的 `critical_task`、`stune_idx` 原厂这一版都没有（后面字段的偏移只差 8）。

CRC 按成员名、类型和枚举值计算，所以"一致"同时证明了定义一字不差。结果：
```
match: 12346, CRC mismatch: 59, missing in build: 11
module_layout   stock 0xeacc760d  built 0xeacc760d  ok
```
`wake_up_process`、`sched_setscheduler`、`__alloc_pages_nodemask`、`input_register_device`、`kobject_uevent_env` 等常用接口都已一致。新增字段全部是零初始化、没有代码使用。

### 5.6 剩下的 59 个：原厂布局确实不同，不能改 CRC

| 类型 | 符号数 | 差异 | 对齐要做什么 |
|---|---|---|---|
| `enum power_supply_property` | 20 | 自编译多 4 个属性：`fake_hvdcp3`（第 75 项）、`battery_input_suspend`、`ti_bus_error_status`、`night_charging`，之后的编号全部错位（0–74 号一致） | 删掉这 4 项，要改 `qpnp-smb5.c`、`bq2597x_charger.c`、`cp_qc30.c` 的充电逻辑 |
| `struct backlight_properties` / `backlight_device` | 10 | 原厂没有 `brightness_clone_backup`、`thermal_brightness_clone_limit`（props 28 / 32 字节），`brightness_clone_store` 不做温控截断；头文件和 apollo-q-oss 的一样 | 删掉这两个字段，要改 `backlight.c` 和 `techpack/display/msm/sde/clone_cooling_device.c` |
| UFS 内部类型（`ufshcd.h` 等） | 29 | 原厂 UFS 驱动更新（含 FFU），只被内置的 UFS 驱动使用 | 不需要 |

方案 B 原计划在布局对齐后把 CRC 换成原厂值。实际结果是：布局对齐的类型 CRC 已经自然一致，不需要替换；剩下 59 个的布局或枚举编号确实和原厂不同，替换 CRC 会让依赖它们的模块加载后读错字段，所以没有做替换。

还有 11 个原厂导出、源码里没有的函数（`init_task_runtime_info`、`mi_uid_type`、`qpnp_pon_uvlo_get/set`、`check_move_unevictable_pages` 等），vendor 模块如果用到会报 `Unknown symbol`，CRC 无关。

### 5.7 后续
1. 刷机验证：`dmesg | grep -iE "disagrees about version|Unknown symbol"`，`lsmod`，WiFi、声音、移动数据。
2. 拿到 `/vendor/lib/modules` 后，只比较模块真正用到的符号，确认是否用到第 5.6 节的 59 个和缺失的 11 个。用到才需要继续对齐。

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
for p in patches/*.patch; do git apply "$p"; done
CLANG_DIR=/path/to/sdclang-10.0.6 GCC_DIR=/path/to/aarch64-linux-android-4.9 ci/build.sh
python3 ci/compare_config.py out/.config ci/stock.config
python3 ci/check_stock_abi.py out/Module.symvers ci/stock_export_crcs.txt out/abi_report.txt
```
宿主机需要 `bc bison flex libssl-dev cpio xz`、`openssl` 命令行（生成模块签名密钥）和 `libtinfo.so.5`。

## 8. KernelSU 集成前已知的情况
- 原厂已开 `KALLSYMS_ALL=y`（atom 需要额外打开，这里不用）。
- `KPROBES` 没开，和 atom 一样走 manual hook。
- 加 KSU 前后都看 `STOCK KERNEL ABI CHECK`，`match` 不能比 12346 少。KSU/SUSFS 动结构体时，新字段和新 `#include` 用 `#ifndef __GENKSYMS__` 包起来（atom 的经验）。
