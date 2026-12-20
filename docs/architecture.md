# 架构

## 数据流

```text
Linux node
  └─ Node Reporter
       ├─ system / block I/O
       ├─ nvidia-smi / NVML / DCGM
       └─ smartctl / smartd / hwmon
                    │ authenticated HTTP(S)
                    ▼
Monitor Server
  ├─ FastAPI routes
  ├─ MonitoringService
  ├─ SQLite WAL
  ├─ Web assets
  └─ MCP read-only tools
```

Reporter 和中心通过公开 JSON 契约通信。Reporter 不导入后端包，中心不依赖节点上的 Python 第三方包。

## 前端边界

浏览器入口是 `frontend/src/main.ts`。Vite 将 `frontend/src/svelte/` 下的 Svelte 5 组件编译为稳定的 `/app.js` 资源。`App.svelte` 负责认证、轮询、URL token 消费、外观偏好、历史导出和分区导航。功能组件通过类型化 props 接收数据和回调。格式化、API 访问和语言目录单独放置，视图只负责渲染。

HTML 文档仍由服务端持有。它只包含启动脚本、样式表、`#app` 挂载点和品牌占位符。部署时的 UI 配置与阻塞式外观脚本因此可以独立于编译后的组件资源。

## 后端边界

- `api` 负责 HTTP、认证依赖、请求体限制和响应格式
- `auth` 负责 viewer、node 和 MCP 凭据校验
- `schemas` 负责严格类型、范围和版本验证
- `service` 负责身份绑定、去重、时序、状态分类和业务用例
- `metrics` 和 `health` 生成聚合视图和告警
- `store` 负责 SQLite WAL、事务、最新快照和历史
- `history`、`storage_history` 和 `exports` 负责时间查询、存储历史和 CSV
- `mcp` 只暴露显式注册的只读查询工具
- `lifecycle` 维护后台采样、离线判定和保留期清理

同步 SQLite 工作运行在线程池，不阻塞 ASGI 事件循环。中心只支持一个 worker，因为内存快照、去重和维护线程属于单进程状态。

## Reporter 边界

`node_reporter/python/reporter.py` 负责采集编排和循环调度。`probes/` 下的模块按系统、GPU、存储和传输拆分。`transport.py` 只读取节点自己的私密配置并负责签名发送。`--snapshot` 模式只从标准输入读取公开采集选项，不读取令牌，不发送网络请求。

## 发布边界

`project_tools` 通过 `configure`、`describe`、`schemas`、`build` 和 `deploy` 提供公开入口。发布包包含后端 wheel、依赖、静态资源、Reporter 和 release manifest。部署器根据 manifest 校验摘要和能力，不导入后端内部模块。

## 数据一致性

报告通过认证、校验和时序检查后才写入 SQLite。写入、最新快照和存储扩展在同一事务中完成。历史查询使用单个读事务，避免不同查询看到不同 WAL 快照。数据库备份应使用 SQLite backup API，不能直接复制正在写入的主文件。
