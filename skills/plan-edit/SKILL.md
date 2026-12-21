---
name: plan-edit
description: Tick, cross out, defer or reorder items on today's plan page that the human and several agents share. Use when you finished something that is on today's plan, or the human tells you in chat that an item is done / dropped / moved to tomorrow / should go first. Agents must sign every change with --by; items the human marked themselves are never changed by an agent.
---

# 今日安排：人和 Agent 一起打勾

今天的安排在 `$OPSKIT_HOME/plan/<日期>/plan.json`，勾选状态在同目录 `ticks.json`，每一次改动都追加进 `log.md`（谁、什么时候、为什么）。

```
PL="python3 -I <本仓库路径>/opskit/plan.py"
$PL show                                   # 先看 id 和现状
$PL tick  write-report --by claude         # 做完了
$PL cross gym   --by claude --reason "用户说今天不去"
$PL defer email-prof --by codex --reason "等对方回信，挪到明天"
$PL notdo  laundry --by claude --reason "用户说不做了"
$PL order-move 3 --to-row 1 --by claude --reason "用户说先做这个"
$PL add --section 下午 --id call-bank --text "给银行回电话" --by claude --reason "用户在对话里加的"
```

规矩（代码里强制）：

- 必须写 `--by <你是谁>`；写 `--by user` 会被拒绝（退出码 2）。人只在页面上点。
- **人自己标过的项，Agent 改不动**（会报 Refused）。
- 画叉、推迟、不做、调顺序、加项必须写 `--reason`。
- 只记真的：没做完不打勾；不删项、不改 id。大改安排请人自己来。
