# 集成和发布

## 稳定接口

外部集成只使用以下接口

- JSON 部署配置
- `project_tools` CLI
- `agent.py` 节点程序
- `release.json` 发布清单
- HTTP 报告和查询协议
- `contracts/*.schema.json`

不要依赖后端内部 Python 类、前端 DOM 结构或 SQLite 表名。

## 能力描述

```bash
python -m project_tools describe
```

输出包含应用名称、契约版本、配置版本、报告版本、发布格式、Reporter 实现、GPU provider、节点认证、存储探针、snapshot 能力和 MCP transport。部署器在生成配置时会比较发布清单与 describe 输出。

## Schema

```bash
just schemas
```

Schema 从运行时 Pydantic 模型导出。修改配置或报告模型时，同时运行 schema 导出和契约测试。

## 发布

```bash
just prepare-wheels
just build /absolute/releases/clusterlens
```

`release.json` 为每个文件记录 SHA-256。部署器只接受摘要匹配的 `server.tar.gz`、`agent.py` 和清单。安装器在目标机器创建独立版本目录，离线安装依赖并运行配置检查。

## 节点兼容性

Reporter 只依赖 Python 3.6+ 标准库。后端要求 CPython 3.13。节点和中心的 `interval`、上报路径和认证策略必须匹配。升级 HMAC、GPU provider 或存储来源时，应同时更新中心策略和对应节点配置。

## 自定义采集器

新增 GPU 或存储来源时，需要同时完成

1. Reporter probe 和配置校验
2. 中心 schema 和报告校验
3. `describe` 能力字段
4. 前端展示或明确的未知值行为
5. contracts、单元测试和独立 Reporter 测试
6. release manifest 和部署器能力检查

不支持的来源必须显式失败，不能自动切换成另一个来源。
