"""Derive node status and human-readable alerts from validated measurements."""


def smart_issues(device):
    if device["read_status"] == "standby":
        return []
    if device["read_status"] == "unavailable":
        return ["无法读取，请检查设备和权限"]
    issues = []
    if device["read_status"] == "partial":
        issues.append("部分数据不可读")
    if device.get("passed") is False or device.get("prefail_now"):
        issues.append("健康检查失败")
    if device.get("critical_warning"):
        issues.append(f"NVMe 严重告警位 0x{device['critical_warning']:02x}")
    for name, label in (
        ("reallocated_sectors", "重映射扇区"),
        ("pending_sectors", "待处理扇区"),
        ("uncorrectable_sectors", "不可校正扇区"),
        ("media_errors", "介质错误累计"),
    ):
        if device.get(name):
            issues.append(f"{label} {device[name]}")
    if (device.get("temperature_c") or 0) >= 65:
        issues.append(f"温度 {device['temperature_c']}°C")
    if (device.get("percentage_used") or 0) >= 90:
        issues.append(f"寿命已用 {device['percentage_used']}%")
    spare, threshold = (
        device.get("available_spare_percent"),
        device.get("spare_threshold_percent"),
    )
    if spare is not None and threshold is not None and spare < threshold:
        issues.append(f"可用备用空间 {spare}% 低于阈值 {threshold}%")
    return issues


def measurement_alerts(system, gpus):
    """Generate alerts from measurements only, separately from probe messages."""
    warnings = []
    if (system.get("memory_percent") or 0) >= 95:
        warnings.append("系统内存使用率达到 95%")
    for disk in system.get("disks", []):
        if (disk.get("percent") or 0) >= 90:
            warnings.append(f"磁盘 {disk['mount']} 使用率 {disk['percent']:.0f}%")
        if (disk.get("inode_percent") or 0) >= 90:
            warnings.append(
                f"磁盘 {disk['mount']} inode 使用率 {disk['inode_percent']:.0f}%"
            )
    for device in system.get("smart", []):
        issues = smart_issues(device)
        if issues:
            warnings.append(f"SMART {device['device']} " + "，".join(issues))
    for gpu in gpus:
        if (gpu.get("temperature") or 0) >= 85:
            warnings.append(f"GPU {gpu['index']} 温度 {gpu['temperature']:.0f}°C")
        extended = gpu.get("nvml") or gpu.get("dcgm") or {}
        if extended.get("ecc_dbe_volatile"):
            warnings.append(
                f"GPU {gpu['index']} 不可校正 ECC 错误累计 {extended['ecc_dbe_volatile']}"
            )
    return warnings


def classify(snapshot):
    warnings = snapshot.setdefault("warnings", [])
    warnings.extend(
        measurement_alerts(snapshot.get("system", {}), snapshot.get("gpus", []))
    )
    snapshot["status"] = "warning" if warnings else "online"
    return snapshot
