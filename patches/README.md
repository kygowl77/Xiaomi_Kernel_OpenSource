# patches/

CI 在编译前按文件名顺序对干净的 `cmi-r-oss` 源码执行 `git apply patches/*.patch`，
任何一个补丁打不上整个编译就失败。仓库里的源码本身不改。

| 补丁 | 作用 |
|---|---|
| 0001 | 结构体布局对齐原厂内核（vendor 模块 ABI）：`module_layout` 和 12346 / 12416 个导出符号 CRC 与原厂一致。详见 `ci/apollo-kernel-build-summary.md` 第 5 节 |

0001 新增了 `MIHW`、`PACKAGE_RUNTIME_INFO` 两个 Kconfig 项，`ci/build.sh` 会打开它们，
所以本地编译也要先打补丁。

以后新增修复（以及 KernelSU 集成）的流程和 atom-kernel 一样：

1. 在一个基于 `cmi-r-oss` 的工作区里先 `git am patches/*.patch`，再改代码并 `git commit`。
2. `git format-patch -1 HEAD --start-number <下一个编号> -o patches/`
3. 在干净源码上 `git apply --check patches/*.patch` 确认能按顺序打上。
4. 内核的 `.gitignore` 忽略了 `patches` 和 `.*`，提交时要 `git add -f patches/...`。
5. 编译后看日志里的 `STOCK KERNEL ABI CHECK`，`match` 不能比 12346 少。
   改动结构体（KSU、SUSFS 等）时，新字段和新 `#include` 要用 `#ifndef __GENKSYMS__` 包起来（atom 的经验）。
