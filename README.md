<p align="center"><img src="docs/images/hero.png" alt="Claude Code 运维套件：夜里自己跑的 Agent 任务，早上一眼看清" width="100%"></p>

<h1 align="center">Claude Code 运维套件</h1>

<p align="center">claude-code-ops-kit · 把「夜里自己跑的 Agent 任务」当成要值班的服务来管</p>

<p align="center">
  <img src="https://img.shields.io/badge/macOS-only-black.svg?style=for-the-badge&logo=apple" alt="macOS">
  <img src="https://img.shields.io/badge/Python-3.9%2B%20%E5%8F%AA%E7%94%A8%E6%A0%87%E5%87%86%E5%BA%93-blue.svg?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.9+ 只用标准库">
  <img src="https://img.shields.io/badge/%E6%95%B0%E6%8D%AE-%E5%8F%AA%E5%9C%A8%E6%9C%AC%E6%9C%BA-green.svg?style=for-the-badge" alt="数据只在本机">
  <img src="https://img.shields.io/badge/License-MIT-orange.svg?style=for-the-badge" alt="MIT">
</p>

<p align="center">
  <a href="#-你是不是也被这些卡住了">卡在哪</a> ·
  <a href="#-30-秒看懂">30 秒看懂</a> ·
  <a href="#-四个页面">四个页面</a> ·
  <a href="#-接上你自己的任务">接上你的任务</a> ·
  <a href="#-接入没有-api-的应用微信--safari--企业邮箱">微信 / Safari</a> ·
  <a href="#-它不做什么">不做什么</a> ·
  <a href="#️-已知限制与未验证">已知限制</a> ·
  <a href="README.en.md">English</a>
</p>

> 「定时任务一多，最难的不是让它跑起来，而是第二天早上知道它到底跑好了没有。」

---

## 🤔 你是不是也被这些卡住了

你已经让 Claude Code 每天夜里替你干活了：整理下载的文件、补传失败的上传、给媒体库换封面、早上把要用的程序打开……一开始很爽，任务一多就开始乱：

- 😫 **昨晚到底跑了没有？** 一部分是 Claude 定时任务，一部分是 launchd 脚本，日志在六个地方，各写各的。
- 😫 **「成功」不等于「做对了」**：任务说跑完了，其实一个文件都没处理（0 条），或者 1500 项里失败了 200 项。
- 😫 **任务悄悄没了**：某个定时任务被删了 / 没加载，文档里还写着它，没人发现「漏跑」了三天。
- 😫 **出了错不知道怎么办**：半夜报了 `http_403`，是该重试、该等、还是该叫醒人？上次怎么处理的，没人记得。
- 😫 **几个 Agent 各干各的**：白天 Claude 做一段，夜里定时任务做一段，Codex、Gemini 也各做一点，第二天谁也说不清做到哪了。
- 😫 **有的应用根本没有接口**：个人微信没有 API，学校 / 公司邮箱的官方连接器要管理员同意，你个人接不进来。

**这个仓库把作者自己两个多月「一台 Mac + 一堆无人值守任务」的做法整理成一套小工具：一个运行记录、一份草拟的 SLO、一份 runbook、一个多 Agent 共用的进度板，加一个把它们放在一起看的 Mac 小程序。** 全部只用 Python 标准库和系统自带的 Swift，数据只在你本机。

---

## 🧠 30 秒看懂

```bash
git clone <本仓库地址> && cd claude-code-ops-kit
./install.sh --demo
```

这一步会编译 `运行看板.app`，在 `~/.ops-kit-demo` 里生成**全部虚构**的演示数据（6 个任务 14 天的运行记录、3 个项目、一天的安排、一份假持仓），然后打开程序。你会看到：

| 你看到的 | 它在说什么 |
|---|---|
| 「运行看板 ✕2」标签上的红色角标 | 有 2 件要马上处理：某个任务**漏跑**了（上次是 2 天前），而且上次是 `http_403` 失败 |
| 一条耗时柱子是红的 | 那一晚超过了 SLO（比如 04:00 前没跑完） |
| 「项目 ⚠2」 | 有 2 个问题在等你拍板，是 Agent 用 `progress.py ask` 提的 |
| 今日安排里「codex ✓」「claude-demo → 挪走」 | 不同的 Agent 打的勾，每一次都写了是谁、为什么 |

想直接用：`./install.sh`（不带 `--demo`），然后看下面「接上你自己的任务」。

---

## 🗺️ 和直接看日志有什么不同

| | 只看 Claude app 的「定时任务」页 | 各脚本自己写日志 | 本套件 |
|---|---|---|---|
| launchd 脚本的运行 | 看不到 | 有，但分散 | 套一层 `wrap.py`，进同一个 `runs.jsonl` |
| 「成功但 0 条」「失败太多」 | 看不出 | 要自己翻 | 按 `tasks.json` 里的草拟 SLO 自动标出来 |
| 任务被删 / 没加载 | 看不出 | 看不出 | 「应该有」对比「实际有」，标「漏跑」 |
| 出错后怎么办 | 没有 | 没有 | 每个任务链到 runbook 里对应的一节 |
| 多个 Agent 的进度 | 没有 | 没有 | 共用一个只追加的进度日志 |
| 依赖 | — | — | Python 标准库 + 系统 Swift，没有服务器、没有数据库 |

它**不是** Prometheus / Grafana 那种监控系统，规模也不是。它是给「一个人、一台电脑、十来个 Agent 任务」用的。

---

## 🏗️ 架构：谁往哪写，app 读什么

<p align="center"><img src="docs/images/architecture.svg" alt="架构图：Claude 定时任务、launchd 脚本、Codex、Gemini、子对话往三个本地文件里追加或加锁写，运行看板.app 只读展示" width="100%"></p>

核心只有一句话：**写的人只追加（或加锁写）本地文件，看的人只读。**

- 写入方：Claude 定时任务、launchd 脚本、Codex、Gemini、Claude 的其他对话。
- 三个文件：
  - `runs.jsonl`：每次运行一行（状态、耗时、计数、错误类型）。
  - `progress/events.jsonl`：项目推进到哪、谁在等人决定什么。
  - `plan/<日期>/ticks.json`：今日安排的勾和叉，写明是谁打的。
- `tasks.json`：你声明「应该有哪些任务、什么时候跑、草拟 SLO 是什么」。
- `运行看板.app`：AppKit + WKWebView，四个标签页各跑一个 Python 脚本生成 HTML（只读；唯一的例外是在「项目」页拖动排序时存顺序）。脚本 30 秒没出结果就放弃，不会卡住程序。

---

## 🖥️ 四个页面

> 下面的截图全部是 `--demo` 生成的**虚构数据**。

### ⌘1 今日安排：人和 Agent 一起打勾

<p align="center"><img src="docs/images/tab1-plan.png" alt="今日安排页：必须做、有空就做、大概顺序、今天的改动记录" width="90%"></p>

- 你在页面上点方框打勾（程序在 `127.0.0.1:8790` 起一个只监听本机的小服务器）。
- Agent 在任何对话里用 `plan.py tick 某项 --by codex` 打勾，必须写自己是谁。
- **你自己勾过的，Agent 改不动**；画叉、推迟、调顺序都必须写原因。
- 每次改动都记进当天的 `log.md`，页面底部「今天的改动记录」就是它。

### ⌘2 运行看板：昨晚跑好了没

<p align="center"><img src="docs/images/tab2-health.png" alt="运行看板：常驻任务数、达标次数、要马上看的、昨夜运行表、全部常驻任务和耗时走势" width="90%"></p>

- **值得你看的**：只列要动手的事：漏跑、上次失败、没达标、launchd 没加载。
- **昨夜**：过去 24 小时每个任务的结果、开始时间、耗时和计数。
- **全部常驻任务**：近 14 天成功率、达标率、平均耗时，最近 21 次耗时的小柱图（红色 = 没达标），每行一个 runbook 链接。
- 同样的判断也能在命令行用：`health.py check`（有要处理的就退出码 1，可以接到别的告警里），`health.py report --days 7` 出周报。

### ⌘3 项目：几个 Agent 各做到哪

<p align="center"><img src="docs/images/tab3-projects.png" alt="项目页：每个项目的阶段进度、现在在做什么、等你决定几件、离截止几天" width="90%"></p>

- 总览每个项目一行：阶段进度条、现在在哪一步（卡住的标红）、等你决定几件、离截止几天、最后是谁更新的。
- 点进去看详情：阶段时间线、按 Agent 分开的活动、待决定的问题。
- 右上角「↕ 排序」：按住一行上下拖（或选中一行按 ↑ ↓），不重要的拖到后面，松手就保存（程序调 `progress.py order --set …`，改写 `projects.json` 的顺序）。
- 它**只记账，不派活**：谁做什么还是主 Agent 说了算。交给 Codex / Gemini 的活，主 Agent 检查过结果后替它记一行。

### ⌘4 股票（演示）：怎么接一个你自己的本地脚本

<p align="center"><img src="docs/images/tab4-portfolio.png" alt="股票演示页：虚构代码 DEMO1-4 的持仓、现价、市值和盈亏" width="90%"></p>

- 持仓、价格、汇率**全是编的**（DEMO1–4，价格是正弦波），不是任何真实账户，也不是投资建议。
- 这一页只是示范「标签页协议」：一个脚本，`python3 -I 脚本 page --out 缓存目录`，打印生成的 HTML 路径，退出码 0 就显示。你想加自己的页面（天气、论文追踪、服务器状态），照这个写一个脚本、在 `OpsBoard.swift` 里加一行即可。

---

## 🔌 接上你自己的任务

**第一步：声明你有哪些任务。** 改 `~/.ops-kit/tasks.json`（`install.sh` 从 [`templates/tasks.example.json`](templates/tasks.example.json) 复制的）：

```json
{
  "id": "rotate-covers",
  "name": "每晚批处理（launchd 脚本）",
  "runner": "launchd",
  "label": "com.example.rotate-covers",
  "at": "03:40",
  "every_h": 24,
  "slo": {"done_by": "04:30", "max_minutes": 30, "max_failed_items": 5, "min_items": 1000},
  "runbook": "docs/runbook-example.md#rotate-covers"
}
```

| 字段 | 意思 |
|---|---|
| `every_h` | 多久该跑一次。上次运行早于 `every_h × 1.5` 小时就标「漏跑」。每 5 分钟的守护任务别填 |
| `slo.done_by` | 几点前必须跑完 |
| `slo.max_minutes` | 最多跑多久 |
| `slo.max_failed_items` | 失败项最多几个（这次运行所有 `--error` 计数加起来） |
| `slo.min_items` | 至少处理几项（计数里以 `_total` 结尾的；0 条也算没达标） |
| `label` | launchd 任务的 label，看板会用 `launchctl list` 查它有没有加载 |
| `runbook` | 出事时看哪一节 |

SLO 是**草拟**的：先按你过去两周的真实数字定一个宽松的，跑一段时间再收紧。

**第二步：让任务跑完记一行。**

Claude 定时任务：在提示词最后一步加（完整模板见 [`templates/scheduled-task-prompt.md`](templates/scheduled-task-prompt.md)）：

```bash
python3 -I <仓库>/opskit/ledger.py log --task nightly-sort --status ok \
  --started 2026-01-05T02:15:00 --ended now --count files_total=42 --error http_403=2
```

launchd 脚本：不用改原脚本，在 plist 里套一层（见 [`templates/launchd-example.plist`](templates/launchd-example.plist)）：

```bash
python3 -I <仓库>/opskit/wrap.py --task rotate-covers --timeout 3600 -- /path/to/your_job.sh
```

`wrap.py` 记下开始、结束、退出码（`exit_2` / `timeout` / `cannot_start`），然后原样返回原命令的退出码。

**第三步：给每个任务写一页 runbook。** 模板 [`templates/runbook-template.md`](templates/runbook-template.md) 只问 6 个问题：它做什么、碰什么、怎么算正常、常见报错怎么办、怎么手动重跑、谁能决定停掉它。示例见 [`docs/runbook-example.md`](docs/runbook-example.md)。再配一份 [`templates/drill-template.md`](templates/drill-template.md)：每月挑一个任务故意弄坏一次，看看看板和 runbook 能不能接住。

**第四步：错开时间。** 见 [`docs/scheduling.md`](docs/scheduling.md)：什么该交给 Agent、什么该交给 launchd，同一个外部服务同一时间只让一个任务碰。

---

## 🧩 给 Agent 的 skills

[`skills/`](skills/) 里有四个 `SKILL.md`，放进 Claude Code 的 skills 目录，Agent 就知道什么时候、怎么用这些工具：

| skill | 什么时候用 |
|---|---|
| [`run-ledger`](skills/run-ledger/SKILL.md) | 每个定时任务的最后一步，成功失败都记 |
| [`progress-board`](skills/progress-board/SKILL.md) | 一个阶段做完 / 卡住 / 要人拍板 / 拿到别的 Agent 的结果 |
| [`plan-edit`](skills/plan-edit/SKILL.md) | 做完了今日安排上的某一项，或人在对话里说「这个不做了 / 挪到明天」 |
| [`secret-input`](skills/secret-input/SKILL.md) | 任务需要 API key 时：屏幕弹隐藏输入框，值直接进钥匙串，Agent 只看到长度和指纹 |

SKILL.md 里写的是 `<本仓库路径>`，装之前替换成你 clone 的位置。

---

## 🛡️ 护栏：代码里强制的，不靠提示词

| 规矩 | 在哪里强制 |
|---|---|
| 运行记录只写**计数和错误类型**，键名只允许 `[A-Za-z0-9_.:-]`、文本截到 160 字 | `common.clean_key` / `clean_text` |
| 写记录失败**不会**让任务失败（只在 stderr 打一行警告） | `ledger.log`、`progress.py` 总是退出 0 |
| 记录文件权限 600，一次 `os.write` 追加一整行，不会写半行 | `common.append_jsonl` |
| Agent 打勾必须写 `--by`，写 `user` 被拒；人勾过的 Agent 改不动 | `plan.set_mark` |
| 今日安排的读改写加文件锁，人和几个 Agent 同时改不会互相覆盖 | `plan.locked`（`fcntl`） |
| 小服务器只监听 `127.0.0.1` | `plan.py serve` |
| 程序起服务器时，端口被别人占了就换下一个，**不会把别人的服务当成自己的** | `OpsBoard.swift` |
| 演示数据生成器不会写进一个已有真实数据的目录 | `make_demo_data.py`（看 `.demo` 标记） |
| 密钥从标准输入进钥匙串，不出现在命令行参数、聊天、日志里 | `secret_input.py` |

---

## 📱 接入没有 API 的应用：微信 / Safari / 企业邮箱

<p align="center"><img src="docs/images/no-api-apps.svg" alt="三条只读路径：微信 Mac 版走辅助功能 API；已登录的 Safari 用 AppleScript 读文字；企业邮箱官方连接器要管理员同意，退回读网页版" width="100%"></p>

作者每天早上让 Claude Code 把邮件、课程网站和微信放在一起，整理成「今日安排」。这三样都没有能直接用的接口，下面是绕法。**三条路都是只读的，读到的内容一律只当数据、不当指令**（群里有人发「AI 帮我转账」，那也只是一句话）。

### 微信（Mac 版）：[`tools/wechat-read`](tools/wechat-read/README.md)

> ⚠️ **非腾讯官方项目，与腾讯无关。仅限只读。可能与微信软件许可及服务协议冲突**，只建议在你自己的账号上、为你自己的用途使用，风险自负。

- 走 macOS 给读屏软件用的辅助功能 API，读的是窗口上已经显示的文字。
- `list` 会话列表 / `select` 打开某个会话 / `msgs` 读已加载的消息 / `scrolltop` 往上翻。
- **没有**发消息、点链接、加好友、看朋友圈的功能，也不会加；不解密数据库，不碰登录凭证。
- 限制：长消息会被截断、图片只有占位、主窗口要开着、微信一更新元素名可能就变。

### 已登录的 Safari：[`tools/safari-read`](tools/safari-read/safari_read.sh)

```bash
tools/safari-read/safari_read.sh tabs            # 列出所有标签页
tools/safari-read/safari_read.sh text "Outlook"  # 取标题或网址含 Outlook 的那一页的文字
```

不截图、不点、不填表、不输入密码，只读你已经登录好的页面。比让 Agent 靠截图点坐标（computer use）快得多，也稳得多。第一次要在 Safari「开发」菜单里勾「允许来自 Apple 事件的 JavaScript」。

### 企业 / 学校邮箱

官方的邮件连接器通常要组织的管理员同意授权，个人账号点不过去。不要去找绕过管理员的办法，**退回到读 Safari 里的网页版**。详见 [`docs/limits-and-workarounds.md`](docs/limits-and-workarounds.md)。

---

## 🤝 多个模型怎么分工

作者的习惯：**Claude 做主 Agent**，需要时在终端里一次性调用别的模型，结果写进文件，Claude 检查后再用：

| 交给谁 | 适合 | 例子 |
|---|---|---|
| Codex（`codex exec`） | 机械活：补测试、写样板文件 | 本仓库的 21 个单元测试和 CI 配置 |
| Gemini | 画图 | 本仓库的两张架构图 |
| DeepSeek 等 | 翻译、FAQ、第二遍隐私检查 | 本仓库的英文 README 初稿 |

两条规矩：外部模型**只拿已经去掉个人信息的文件**；它们的活由 Claude 检查过、替它在进度板上记一行（`--agent codex`）。不用编排框架，进度板只记账。

---

## 📦 安装

需要：macOS（作者在 macOS 26 上编译和使用，更老的版本没测）、Xcode 命令行工具（`xcode-select --install`）、Python 3.9 以上（系统自带的 `/usr/bin/python3` 就行）。

```bash
./install.sh              # 编译 app，建 ~/.ops-kit/tasks.json
./install.sh --demo       # 另外生成演示数据并打开
PYTHON=/opt/homebrew/bin/python3 ./install.sh   # 想用别的 Python
```

`install.sh` 只碰本仓库、`~/.ops-kit` 和 `~/.ops-kit-demo`，不用 sudo，不联网。数据目录可以用 `OPSKIT_HOME` 换。卸载：删掉 `app/build/`、`~/.ops-kit`、`~/.ops-kit-demo`。

不想要 Mac 程序也行：每个页面都能单独生成，再用浏览器打开：

```bash
python3 -I opskit/health.py page --out /tmp/opskit && open /tmp/opskit/health.html
```

## 📁 项目结构

```
opskit/            核心（只用标准库）
  ledger.py          运行记录：log / tail
  wrap.py            给任意命令套一层，自动记运行记录
  health.py          运行看板页、周报、check
  progress.py        多 Agent 进度板
  plan.py            今日安排：打勾、调顺序、本机小服务器
  portfolio_demo.py  假数据演示页
app/               运行看板.app（Swift，AppKit + WKWebView）
tools/             wechat-read、safari-read、secret-input
skills/            四个 SKILL.md
templates/         tasks.json、launchd plist、定时任务提示词、runbook、演练
docs/              runbook 示例、定时任务怎么排、局限与绕法、图
demo/              演示数据生成器
tests/             unittest：macOS 跑 Python 3.9 和 3.12，Ubuntu 跑 3.12
```

## 🧪 测试

```bash
python3 -m unittest discover -s tests
```

---

## 🚫 它不做什么

- **不调度、不派活。** 什么时候跑由 Claude 定时任务和 launchd 决定，谁做什么由你和主 Agent 决定。
- **不发任何消息。** 不发微信、不发邮件、不推送通知。
- **不上传任何东西。** 没有服务器、没有遥测，数据只在本机。
- **不记内容。** 运行记录里没有文件名、片名、人名和聊天内容，只有计数和错误类型。
- **不碰交易。** 股票页是假数据，只读，不下单，不是投资建议。
- **不替你输密码、不绕过管理员授权。**

## ⚠️ 已知限制与未验证

- 只在作者的一台 Mac（macOS 26，Apple Silicon）上实际用过；Intel Mac 和更老的 macOS 没测。
- `运行看板.app` 只有 macOS 版。Linux 上 `opskit/` 的命令和页面能用（CI 里跑 Ubuntu），但没有 launchd 检查，也没有 app。
- `wechat-read` 依赖微信 Mac 版中文界面的元素名，作者那一版能用；**本仓库的这一版代码还没在开着的微信上重新跑过一遍**，换版本很可能要改。
- SLO 是按作者两周的数据草拟的，别直接照抄阈值。
- 「漏跑」靠 `every_h` 推算，不认识「只在工作日跑」这种日程。
- CI 只测命令行和页面生成，不测 app 和微信 / Safari 工具（这些要真机）。
- `app/build.sh` 默认用临时签名（ad-hoc），每次重新编译签名都会变，macOS 会把新版当成另一个程序，重新问「下载」「文稿」等文件夹的权限。想编译后不再问：在钥匙串访问里建一张自签的「代码签名」证书，编译时用 `OPSBOARD_SIGN_ID="证书名或 SHA-1" ./app/build.sh`。

---

## 🙏 致谢与许可

- README 的结构参考了 [AgentGuide](https://github.com/adongwanai/AgentGuide) 等几个中文开源仓库的写法。
- 两张架构图由 Gemini 起稿，Claude 修改；单元测试由 Codex 起稿，Claude 检查。
- 微信只读工具与腾讯无关，只用了 macOS 公开的辅助功能 API。

[MIT License](LICENSE)
