---
name: secret-input
description: Get an API key or token from the human without it ever appearing in chat or the terminal - a macOS hidden-input dialog saves it straight into the Keychain (and optionally a .env file); the agent only sees the name, length and an 8-character fingerprint. Use whenever a task needs a secret, before ever asking the human to paste one, and to run a command with stored keys.
---

# 安全卡片：不让密钥经过 Agent

```
S="python3 -I <本仓库路径>/tools/secret-input/secret_input.py"
$S set OPENAI_API_KEY                         # 屏幕上弹隐藏输入框，人自己粘贴
$S set OPENAI_API_KEY --env-file .env         # 同时写进 .env（权限 600）
$S check OPENAI_API_KEY                       # 只输出：有没有、长度、指纹
$S run OPENAI_API_KEY -- python3 my_job.py    # 把钥匙串里的值作为环境变量给这个命令
$S delete OPENAI_API_KEY
```

规矩：

- 永远不要让人把密钥贴进对话，也不要 `echo`、`cat`、`print` 它。核对只看长度和指纹。
- 钥匙串里的条目名是 `agent-secret:<名字>`，用的是 macOS 自带的 `security` 命令，值从标准输入传，不会出现在进程列表里。
- 只在 macOS 上能弹窗；别的系统请用各自的密钥管理工具。
