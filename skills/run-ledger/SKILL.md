---
name: run-ledger
description: Record one line per run of an unattended job (a Claude scheduled task or a launchd script) into the shared run ledger, so the ops board can show what ran last night, what failed and what was missed. Use as the LAST step of every scheduled task, success or failure, and when asked "did last night's jobs run?" (read with tail / health check).
---

# 运行记录（run ledger）

每个无人值守的任务跑完都记一行，运行看板只读这一个文件（`$OPSKIT_HOME/runs.jsonl`，默认 `~/.ops-kit`）。

```
KIT=<本仓库路径>
python3 -I $KIT/opskit/ledger.py log --task nightly-sort --status ok \
  --started 2026-01-05T02:15:00 --ended now \
  --count files_total=42 --count files_moved=40 --error http_403=2
```

规矩：

- **成功、失败、跳过都要记**。失败时 `--status fail`，原因写成错误类型计数（`--error timeout=1`），不要贴整段日志。
- 只写**计数和错误类型**，不写文件名、片名、人名、聊天内容。
- 记录失败不影响任务本身：命令出错只在 stderr 打一行警告，退出码仍为 0，不要重试。
- 计数名以 `_total` 结尾的会被拿去和 tasks.json 里的 `min_items` 比（比如 0 条就报警）。
- launchd 脚本不用改代码：`python3 -I $KIT/opskit/wrap.py --task <名字> -- <原命令>`。

查看：`ledger.py tail -n 20 [--task 名字]`；昨夜体检：`health.py check`（有严重问题时退出码 1）。
