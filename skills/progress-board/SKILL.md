---
name: progress-board
description: Record where each ongoing project stands (stage started / done / blocked, a question waiting for the human, a short note) in a shared event log that every agent writes to, so the ops board's Projects tab shows all projects at a glance. Use when you finish a stage, get blocked, need the human to decide something, or get results back from another agent (Codex, Gemini, a side session). It only records; it never schedules or starts agents.
---

# 项目进度板

所有 Agent（Claude、Codex、Gemini、子会话）都往同一个 `$OPSKIT_HOME/progress/events.jsonl` 追加一行。不改旧记录，现状是把记录从头叠一遍算出来的。

```
P="python3 -I <本仓库路径>/opskit/progress.py"
$P add --id blog --name "个人博客" --goal "上线 3 篇" --deadline 2026-02-01 --stage 选题 --stage 写稿 --stage 上线
$P log --project blog --stage 写稿 --status doing --note "第 1 篇初稿" --agent claude
$P log --project blog --stage 写稿 --status done --note "Codex 补了图注" --agent codex   # 替别的 Agent 记
$P ask --project blog --question "第 2 篇用英文还是中文？" --agent claude
$P resolve --project blog --id <ask 的编号> --answer "中文"
$P list        # 总览
$P show blog   # 详情
```

什么时候记：一个阶段开始 / 做完 / 卡住；要人拍板；拿到别的 Agent 的结果。一天别记几十行，一步一行就够。

规矩：

- 交给别的模型做的活，由主 Agent 拿到结果、**检查过**之后替它记（`--agent codex`）。
- note 一句话，写结论不写过程，不写密钥和私人内容。
- 记录失败不影响手上的事，不用重试（命令总是退出 0）。
