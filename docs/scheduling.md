# 定时任务：Claude 定时任务 vs launchd，怎么分工、怎么错开

## 两种任务怎么选

| | Claude Code 定时任务 | launchd（macOS 自带） |
|---|---|---|
| 谁在干活 | Agent 按提示词执行，会自己判断 | 普通脚本，按代码执行 |
| 适合 | 要判断的事：文件该归哪类、报错是不是新的、要不要问人 | 规则清楚的事：截帧、调一次 API、开一个程序 |
| 前提 | Claude app 开着、电脑醒着 | 登录着就跑，app 关着也跑 |
| 花费 | 每次消耗模型额度 | 几乎为零 |
| 运行记录 | app 里有，每次一个对话 | 只有你自己写的日志 → 用 `wrap.py` 记进 runs.jsonl |
| 出错时 | 能把没见过的错误原样写进报告 | 只能按代码里写好的分支处理 |

经验：**能写成规则的写成脚本交给 launchd，要判断的才交给 Agent。** 一个任务里两样都有时，让脚本做机械部分、输出结构化结果，Agent 只读结果做判断。

## 错开的规矩

1. **规定一个最早开始时间**（作者是 02:15，人最晚工作到 2 点），免得和你自己抢电脑。
2. **同一个外部服务，同一时间只让一个任务碰。** 两个任务都读同一个云盘，隔开几个小时。
3. **最吃资源的放在中间**：16 GB 内存的 Mac 上，批量截帧放在归档之后、天亮之前。
4. **早上要用的东西最后做**：比如 06:30 把播放器打开，放在所有夜间任务之后。
5. Claude 定时任务有随机延迟（作者那里约 0–12 分钟），排时间时留出余量。
6. 「每 5 分钟」这种守护任务，只在**真正动手时**记一行，tasks.json 里不要给它设 `every_h`，否则会被误报漏跑。

## 让 launchd 任务也进运行记录

不改原脚本，套一层：

```bash
python3 -I opskit/wrap.py --task rotate-covers --timeout 3600 -- /path/to/your_job.sh
```

完整的 plist 见 [`templates/launchd-example.plist`](../templates/launchd-example.plist)。

## 让 Claude 定时任务也进运行记录

在提示词最后一步加一行命令，见 [`templates/scheduled-task-prompt.md`](../templates/scheduled-task-prompt.md)。失败也要记。
