# Rebuild baseline

当前源码未冻结；上游HEAD不代表本地patch。

```json
{
  "upstream": {
    "nautilus-trader": "6165705c88f85d495c9d254179e6eb7743fedf5a",
    "market-maker-rs": "16299cf882bfa2dfc0464ad92661677023ab0147",
    "microstructure-sim": "5791c7a7bfd9b0e485e68a55bb7c24d4123d4b7f"
  },
  "python": "Python 3.12.3",
  "toolchain": "1.98.0",
  "source_state": "UNCOMMITTED_REBUILD_IN_PROGRESS",
  "nt_target": "runtime/nt-source-p9/target",
  "lattice_target": "target",
  "free_bytes": 10035179520,
  "production": "DEFERRED"
}
```

本地patch提交、锁hash、构建与实际加载hash将在统一提交冻结后记录；旧产物不作为重建PASS。
