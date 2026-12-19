# 存储指标

存储监控包含文件系统容量、块设备 I/O 和可选的 SMART 健康数据。三类数据独立采集，某一类不可用不会丢弃其他类别。

## 文件系统

Reporter 读取挂载点的 `statvfs`，提供总容量、已用、可用、使用率、inode 总量和 inode 使用率。网络文件系统可以提供容量，但不代表后端物理盘可读。

使用率按 `used / (used + available)` 计算。达到 90% 会产生关注提示。

## 块设备 I/O

Reporter 读取 `/proc/diskstats` 和 `/sys/block`，保留整盘并排除分区、loop、ram、zram、device-mapper 和光驱。指标包括

- `read_bytes_s` 和 `write_bytes_s`
- `read_iops` 和 `write_iops`
- `read_latency_ms` 和 `write_latency_ms`
- `busy_percent`
- `in_flight`

速率来自相邻采样的计数差。设备变化、计数器重置或没有前一采样时显示未知。明细最多 128 个设备。

## smartctl 直读

```json
{
  "storage": {
    "smart": true,
    "source": "smartctl",
    "devices": ["/dev/sda", "/dev/nvme0n1"],
    "timeout": 5
  }
}
```

应用只执行只读 SMART 查询，不安装 smartctl、不调用 sudo、不修改 SMART 设置、不启动自检。可读取的字段包括设备型号、协议、温度、通电时间、通电次数、重映射扇区、待处理扇区、不可校正扇区、NVMe 寿命、备用空间、介质错误和严重告警位。

## system 健康来源

当 Reporter 账户不能直读设备时，可以使用

```json
{"storage":{"smart":true,"source":"system","devices":["/dev/sda","/dev/nvme0n1"]}}
```

ATA 设备从 `/var/lib/smartmontools` 中匹配 root 所有且不可被普通用户写入的 smartd 属性日志。日志必须是新鲜且格式完整的记录。结果标注 `source: smartd` 和 `observed_at`。

NVMe 设备读取 Linux hwmon 的 `temp1_input`，结果标注 `source: hwmon`。hwmon 和 smartd 只提供观测数据，不提供整盘健康结论，因此 `passed` 保持未知。

## 历史和告警

存储趋势包含平均读写速率、平均 IOPS、设备忙碌率峰值和最高盘温。无效读数不参与平均。文件系统达到 90%、SMART 失败、重映射或待处理扇区非零、NVMe 严重告警位非零、温度达到 65°C 或寿命达到 90% 会产生关注提示。

历史 API 可通过 `GET /api/export.csv?metrics=storage` 导出存储统计。第一次收到有效存储数据时，SQLite 才创建 `storage_samples` 表。
