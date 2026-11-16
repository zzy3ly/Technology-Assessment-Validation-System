# 项目目录

- `sources/`：后端智能体、工作流、工具和 Web API。
- `frontend/agentic-seek-front/`：React 应用；`src/components/` 只保留当前使用的组件。
- `tests/`：功能与回归测试，不能仅因文件多就删除。
- `benchmarks/`：可复现实验、数据集、夹具和评分工具。
- `benchmarks/audits/`：依赖本地实验产物的离线审计，不属于普通回归测试。运行：`python -m unittest discover -s benchmarks/audits`，需先运行 `python -m benchmarks.run_recovery_ab` 生成数据。
- `docs/`：使用说明、架构图、截图；`reports/` 保存历史实验报告。
- `scripts/`：安装和端到端检查脚本。
- `prompts/`、`skills/`：提示词和可复用能力。
- `llm_router/`、`llm_server/`：模型路由和服务。
- 根目录保留启动入口、依赖声明、Docker 配置与项目说明，避免破坏现有安装流程。

## 本地生成目录

`test_outputs/` 存放实验生成数据，`workspace/` 存放用户工作文件，`.web-runtime/` 存放本机日志与运行记录。这些内容不提交 Git。历史报告描述的是当时运行结果，其原始产物路径仍指向 `test_outputs/`。

本次清理删除了未被入口引用的旧布局、主题按钮、颜色表、样式和性能统计文件；保留当前主题上下文与有效测试。没有删除本地环境、配置、用户工作文件或运行记录。
