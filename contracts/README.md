# 公开契约

`contracts/` 保存 ClusterLens 的机器可读 JSON Schema。它们描述部署配置、中心配置、节点配置、GPU 配置、存储配置、UI 配置和 version 1 报告。

文件由项目工具导出

```bash
just schemas
```

运行时校验以 Python Pydantic 模型为准，Schema 用于部署器、编辑器和外部集成的预校验。Schema 不包含令牌、SSH 密钥、数据库路径或其他私密运行状态。

## 版本规则

- 配置和报告版本使用严格整数
- 未知字段默认拒绝
- 数字拒绝 NaN 和 Infinity
- 节点名称、设备路径、URL 和枚举值有明确范围
- 认证、GPU、存储和 MCP 能力由 `python -m project_tools describe` 声明

修改契约时应同时更新运行时模型、导出的 Schema、Reporter 校验、部署器能力检查和测试。
