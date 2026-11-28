# Planner 环境调查与计划细化

Planner 现在可以先收集证据再生成计划。原有专职 Agent 和状态机继续负责实际执行。

## 执行流程

1. 进入 PLANNING 后，程序查询当前 Agent/工具注册表。代码、文件任务（或要求文件能力的 Skill）还会读取 WORK_DIR 的一层目录及存在的 README、pom.xml、pyproject.toml、package.json、requirements.txt、go.mod。普通聊天跳过目录扫描。缺失信息保持未知，不自动猜测语言或测试命令。
2. 模型可直接输出最终计划，也可输出一个查询 JSON 块。程序只分发明确列出的只读操作，将证据反馈给模型，再继续规划。
3. 计划仍使用 `id`、`agent`、`task`、`need` 字段。文件或网页调查步骤可加 `refine_after: true`，成功后触发一次有预算的后续计划检查；无须等待步骤失败。
4. 细化只能改变尚未执行的任务，不能删除全部待执行工作。代码检查已执行前缀（包括失败恢复中的旧节点）的任务字段完全一致，保留原有结果和游标。合法细化记录 READY -> READY 的 `plan_refined` 事件，不占失败重规划额度。
5. 观察证据、查询次数、细化次数和待细化标记进入 checkpoint。恢复时检查本地证据的路径、文件大小和修改时间；网页、搜索和 Agent 报告无法据此复核，标为过期。重新收集有限的 preflight 信息，查询/细化预算不重置。初始规划、失败重规划、成功后细化与恢复规划都能获得当前证据和 Skill 要求。

## 查询协议

```json
{"queries":[{"tool":"read_file","arguments":{"path":"pom.xml","start_line":1,"max_lines":80}}]}
```

查询与计划不能混在同一个 JSON 对象里。支持 `list_directory`、`read_file`、`search_code`、`list_capabilities`。存在 Web 搜索工具时额外开放 `web_search` 和 `read_web_page`；搜索复用现有工具，静态网页读取使用有超时的 HTTP 请求，不执行网页脚本。

路径相对 WORK_DIR，解析后的路径必须仍在该目录内。接口不提供 Shell、文件写入或代码执行。查询不会调用可执行 Shell 的完整 FileAgent。文件读取最多 64 KB，单项证据最多 6,000 字符；目录最多采样 256 项；代码搜索只覆盖最多 64 个文件的前 120 行，最多返回 30 条匹配。截断或未命中不代表不存在。

证据区分 `observation` 与 `agent_report`，保存来源、时间和内容哈希，本地文件另存大小/修改时间与行范围。Agent 的文本报告不等于独立验证结果。模型输入中的证据正文另截至每项 1,500 字符，必要时可查询更具体的行范围。

## 配置与限制

`.env` 可设置：

| 变量 | 默认值 | 含义 |
| --- | --- | --- |
| PLANNER_GROUNDING_ENABLED | true | 开启调查与查询；false 保留原规划流程 |
| PLANNER_QUERY_BUDGET | 4 | 一个工作流中模型可请求的查询次数，跨重规划和恢复累计 |
| PLANNER_QUERY_TIMEOUT | 20 | 单次查询及 preflight 的等待上限（秒） |
| PLANNER_MAX_REFINEMENTS | 2 | 成功调查后的计划检查次数，包括 NO_UPDATE 和被拒绝的修改 |

固定 preflight 独立于模型查询额度：最多一次能力查询、一次目录读取、六次配置读取。重复查询按工具名与参数缓存，但仍消耗请求额度，防止循环请求；过期证据不会直接复用。非法查询、错误与超时作为反馈返回，不能无限延长格式修复循环。失败重规划仍使用原有额度。

本地读取在工作线程中进行，HTTP 也有连接/读取超时。`asyncio.wait_for` 限制 Planner 等待时间，但不能强杀已运行的 Python 线程；底层读取可能稍后完成。这里只支持静态网页文本，不替代 BrowserAgent 的交互浏览。调查依赖任务关键词和 Skill，未识别的任务仍可按需查询或安排调查节点。

细化错误保留旧计划并记录错误；它不是自动保证计划正确的验证器。被修改的文件通过大小和修改时间失效检查，并非完整文件内容审计。当前不为未知任务承诺正确率提升。

## 验证与配对实验

离线回归测试（不调用真实模型 API）：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_plann*.py" -q
```

真实模型三组配对实验入口：

```powershell
.\.venv\Scripts\python.exe -m benchmarks.run_planner_grounding_ab --live --repeats 3
```

该命令使用 config.ini/.env 中的模型，会产生 API 成本并执行模型工具。每条用例、每组实验使用独立临时目录，分组顺序按固定种子打乱：baseline 关闭调查；preflight 仅固定调查；grounded 开启查询和成功后细化。baseline 使用同一份修正后的 Prompt，因此比较的是调查机制增量，并非旧仓库版本。

记录最终独立测试结果、原测试是否保持不变、真实工具调用及重复签名次数、token 使用、耗时和计划修改次数。工具计数口径为注册工具的 execute 调用、规划 observe 调用，以及浏览器 go_to/fill_form 动作；规划查询内部调用搜索工具时去掉嵌套重复计数。重复定义为同一组内相同入口与参数再次执行，不等于“无用调用”。

默认只有一个代码修复开发用例，用于联调，不能据此声称普遍收益。`--cases benchmarks/planner_live_cases.json` 提供邮件修复、嵌套账单计算和 SQLite 报表三个开发任务；`--arms grounded` 可只跑完整查询版。验证命令属于可信实验配置，不传给模型。每次运行保存修复前后的测试输出、工具调用和工作流快照，受保护文件也会检查是否保持不变。

2026-11-28 已进行真实模型实测，完整结果及已发现的限制见 [实测记录](reports/planner_live_report_2026-11-28.md)。目前不能据此承诺普遍收益。
