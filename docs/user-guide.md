# 网页使用

## 登录

打开中心地址，输入 viewer 令牌。网页令牌只用于读取中心 API，不能用于节点上报和 MCP。浏览器把令牌保存在同源 localStorage，不放入 Cookie。

受控环境可以使用 URL 参数快速登录

```text
https://monitor.example.test/?token=<viewer-token>
```

页面会使用该令牌请求一次 viewer API，验证成功后把 `token` 从地址栏移除，再按普通登录流程保存令牌。无效令牌仍会显示登录框，重复的 `token` 参数会被拒绝。URL 令牌可能被浏览器历史、代理访问日志、Referer 或截图记录，不要通过聊天、共享书签或第三方跳转传播。生产环境优先使用登录框、受控浏览器启动参数或短时访问凭据。

## 概览

概览显示节点总数、在线、告警、离线和待上报数量。节点卡片包含 CPU、内存、GPU 数量、利用率、磁盘使用率和最后上报时间。未知值显示 `—`。

![集群运行总览](images/dashboard.png)

状态含义

- 在线表示最近报告有效且没有告警
- 告警表示指标或采集过程需要关注
- 离线表示超过 `stale_after` 或采集明确失败
- 待上报表示服务启动后还没有收到报告

## 节点详情

节点详情按区域展示系统、挂载点、块设备、SMART、GPU 和进程。NVML 节点可查看温度、显存、时钟、PCIe、ECC 和性能状态。进程列表显示 GPU 关联的 PID、用户和显存，权限不足时显示未知。

![节点详情](images/node-inspector.png)

磁盘区域区分文件系统容量、块设备 I/O 和 SMART 来源。smartd 和 hwmon 数据会显示来源和观测时间。

![存储和 SMART 详情](images/storage-inspector.png)

## 历史

在资源趋势中选择 CPU、内存、GPU、显存或磁盘读写。时间范围最长 31 天。缺失采样保留空档，不会插值为零。存储趋势额外显示 IOPS、忙碌率峰值和最高盘温。

![存储历史](images/storage-history.png)

## 导出

普通导出使用

```text
GET /api/export.csv
```

存储导出使用

```text
GET /api/export.csv?metrics=storage
```

导出结果使用 UTF-8 BOM 和固定列顺序，适合电子表格打开。节点名称中的公式前缀会被转义。

## 外观

页面支持系统、浅色和深色模式，以及八种配色。石板灰和砂岩灰降低了饱和度，适合长时间查看。站点可以通过 UI 配置提供标题、品牌、图标、工作区和默认主题。个人偏好保存在浏览器本地，不影响其他用户。

![克制的石板灰配色](images/palette-slate.png)
