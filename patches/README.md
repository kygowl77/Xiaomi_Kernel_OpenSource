# patches/

CI 在编译前按文件名顺序对干净的 `cmi-r-oss` 源码执行 `git apply patches/*.patch`，
任何一个补丁打不上整个编译就失败。仓库里的源码本身不改。

当前没有补丁：`cmi-r-oss` + SDClang 10.0.6 不需要任何源码修改就能编译通过。

以后新增修复（以及 KernelSU 集成）的流程和 atom-kernel 一样：

1. 在一个基于 `cmi-r-oss` 的工作区里先 `git am patches/*.patch`，再改代码并 `git commit`。
2. `git format-patch -1 HEAD --start-number <下一个编号> -o patches/`
3. 在干净源码上 `git apply --check patches/*.patch` 确认能按顺序打上。
4. 内核的 `.gitignore` 忽略了 `patches` 和 `.*`，提交时要 `git add -f patches/...`。
5. 编译后看日志里的 `STOCK KERNEL ABI CHECK`，确认改动没有让导出符号的 CRC 变得更差。
