"""Stable CSV columns and an opt-in storage export, independent of HTTP and SQL."""

import csv
import io

COMMON_COLUMNS = (
    ("samples", "样本数"),
    ("coverage", "采集覆盖率(%)"),
    ("availability", "观测在线率(%)"),
)
USAGE_COLUMNS = (
    ("avg_gpu", "GPU平均使用率(%)"),
    ("peak_gpu", "GPU单卡峰值(%)"),
    ("avg_gpu_memory", "显存平均使用率(%)"),
    ("avg_cpu", "CPU平均使用率(%)"),
    ("avg_memory", "内存平均使用率(%)"),
    ("busy_gpu_hours", "繁忙GPU卡时(>=10%)"),
    ("observed_gpu_hours", "有效观测GPU卡时"),
)
STORAGE_COLUMNS = (
    ("avg_disk_read_bytes_s", "磁盘平均读取(B/s)"),
    ("avg_disk_write_bytes_s", "磁盘平均写入(B/s)"),
    ("avg_disk_read_iops", "平均读IOPS"),
    ("avg_disk_write_iops", "平均写IOPS"),
    ("peak_disk_busy_percent", "单盘忙碌率峰值(%)"),
    ("peak_disk_temperature_c", "单盘最高温度(°C)"),
)


def history_csv(history, *, storage=False):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    columns = COMMON_COLUMNS + (STORAGE_COLUMNS if storage else USAGE_COLUMNS)
    writer.writerow(
        [
            "服务器",
            "开始时间(Unix秒)",
            "结束时间(Unix秒)",
            *(label for _, label in columns),
        ]
    )
    for row in history["stats"]:
        name = row["host"]
        # Avoid spreadsheet formula injection from a locally configured hostname.
        if name.startswith(("=", "+", "-", "@", "\t", "\r")):
            name = "'" + name
        values = (row.get(key) for key, _ in columns)
        writer.writerow(
            [
                name,
                history["start"],
                history["end"],
                *(
                    round(value, 3) if isinstance(value, float) else value
                    for value in values
                ),
            ]
        )
    return ("\ufeff" + stream.getvalue()).encode()
