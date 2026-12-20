# 项目布局

这是当前目录结构，不是未来改造计划。

```text
backend/src/monitor/       中心服务
backend/tests/              后端测试
frontend/src/main.ts        Vite 入口，挂载 Svelte 应用
frontend/src/svelte/        Svelte 5 页面、组件和 stores
frontend/src/locales/       中文和英文语言目录
frontend/public/            服务端 HTML 模板和共享视觉 token
frontend/tests/             前端单元测试和浏览器测试
node_reporter/python/      独立节点 Reporter
node_reporter/tests/       Reporter 测试
project_tools/              配置、发布、部署和 schema CLI
contracts/                  公开 JSON Schema
examples/                   本机、多节点和 MCP 示例
docs/                       使用、协议和运维文档
dist/                       本地生成的发布产物
```

## 后端模块

`api` 是 HTTP 适配层，`service` 是业务用例，`store` 是持久化层，`schemas` 是输入输出契约，`metrics`、`health` 和 `history` 是指标计算，`mcp` 是只读工具协议。

## Reporter 模块

`reporter.py` 负责调度和错误边界。`probes/system.py`、`block_io.py`、`nvidia_smi.py`、`nvml.py`、`dcgm.py`、`smart.py` 和 `linux_health.py` 负责独立采集。`probes/transport.py` 负责配置、签名和发送。

## 构建输出

`dist/server.tar.gz` 是中心发布包，`dist/agent.py` 是节点单文件程序，`dist/release.json` 是摘要和能力清单。发布目录不应提交到 Git。
