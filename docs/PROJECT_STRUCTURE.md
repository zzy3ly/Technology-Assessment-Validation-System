# 项目目录

- `sources/`：后端智能体、工作流、工具和 Web API。
- `frontend/agentic-seek-front/`：React 应用；`src/components/` 只保留当前使用的组件。
- `tests/`：Python 功能、回归和评测结果审计；`smoke/` 集中存放端到端检查入口。
- `benchmarks/`：可复现实验、数据集、夹具和评分工具。
- 评测审计集中在 `tests/test_recovery_benchmark.py` 等文件；依赖本地产物的检查需先运行对应的 `benchmarks` 脚本。
- `docs/`：使用说明、架构图、截图；`reports/` 保存历史实验报告。
- `scripts/`：安装辅助脚本。
- `frontend/agentic-seek-front/src/__tests__/`：前端测试。保留在 React 源码范围内，以兼容 react-scripts；`src/setupTests.js` 是框架自动读取的初始化入口。
- `prompts/`、`skills/`：提示词和可复用能力。
- `llm_router/`、`llm_server/`：模型路由和服务。
- 根目录保留启动入口、依赖声明、Docker 配置与项目说明，避免破坏现有安装流程。

## 本地生成目录

`tests/artifacts/` 存放实验生成数据，`workspace/` 存放用户工作文件，`.web-runtime/` 存放本机日志与运行记录。这些内容不提交 Git。历史报告描述的是当时运行结果，其原始产物路径仍指向 `tests/artifacts/`。

README 及其展示截图、安装所需文件、模型配置和运行资源保留。临时截图、缓存与本地日志可以清理；模型文件、虚拟环境、密钥和 `workspace/` 用户工作文件不作为垃圾删除。
