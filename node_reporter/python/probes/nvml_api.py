"""Small read-only subset of the Linux NVML ABI. Load only in the probe child."""


class NvmlApi:
    """Typed calls to libnvidia-ml.so.1. Unsupported device queries return None."""

    def __init__(self, library=None):
        import ctypes as c

        self.c = c
        if library is None:
            try:
                library = c.CDLL("libnvidia-ml.so.1")
            except OSError:
                # On NixOS the active driver is outside the standard linker path.
                library = c.CDLL("/run/opengl-driver/lib/libnvidia-ml.so.1")
        self.library = library

        class Memory(c.Structure):
            _fields_ = [
                ("total", c.c_ulonglong),
                ("free", c.c_ulonglong),
                ("used", c.c_ulonglong),
            ]

        class Utilization(c.Structure):
            _fields_ = [("gpu", c.c_uint), ("memory", c.c_uint)]

        class LegacyProcess(c.Structure):
            _fields_ = [("pid", c.c_uint), ("used", c.c_ulonglong)]

        class Process(c.Structure):
            # nvmlProcessInfo_t for both the v2 and v3 entry points.
            _fields_ = LegacyProcess._fields_ + [
                ("gpu_instance", c.c_uint),
                ("compute_instance", c.c_uint),
            ]

        self.memory_type, self.util_type = Memory, Utilization
        self.process_types = (("_v3", Process), ("_v2", Process), ("", LegacyProcess))

    def _function(self, name, *types):
        function = getattr(self.library, "nvml" + name, None)
        if function is not None:
            function.argtypes = types
            function.restype = self.c.c_int
        return function

    def __enter__(self):
        init = self._function("Init_v2")
        if init is None or self._function("Shutdown") is None or init() != 0:
            raise OSError("NVML initialization failed")
        return self

    def __exit__(self, *_exc):
        self.library.nvmlShutdown()

    def _query(self, name, output, *args):
        inputs = [type(arg) for arg in args]
        function = self._function(name, *inputs, self.c.POINTER(output))
        value = output()
        if function is None or function(*args, self.c.byref(value)) != 0:
            return None
        return value

    def text(self, name, *args):
        c = self.c
        inputs = [type(arg) for arg in args]
        function = self._function(name, *inputs, c.POINTER(c.c_char), c.c_uint)
        value = c.create_string_buffer(256)
        if function is None or function(*args, value, len(value)) != 0:
            return None
        text = value.value.decode("utf-8", "replace")
        return text[:255] if text and text.isprintable() else None

    def count(self):
        count = self._query("DeviceGetCount_v2", self.c.c_uint)
        if count is None or count.value > 128:
            raise OSError("NVML device count unavailable")
        return count.value

    def handle(self, index):
        result = self._query(
            "DeviceGetHandleByIndex_v2", self.c.c_void_p, self.c.c_uint(index)
        )
        return result if result is not None and result.value else None

    def scalar(self, device, name, maximum, *enums, wide=False):
        output = self.c.c_ulonglong if wide else self.c.c_uint
        args = [self.c.c_uint(n) for n in enums]
        value = self._query("DeviceGet" + name, output, device, *args)
        if value is None or value.value > maximum:
            return None
        return value.value

    def memory(self, device):
        return self._query("DeviceGetMemoryInfo", self.memory_type, device)

    def utilization(self, device):
        return self._query("DeviceGetUtilizationRates", self.util_type, device)

    def processes(self, device, kind):
        c = self.c
        for suffix, record in self.process_types:
            function = self._function(
                "DeviceGet" + kind + "RunningProcesses" + suffix,
                c.c_void_p,
                c.POINTER(c.c_uint),
                c.POINTER(record),
            )
            if function is None:
                continue
            # The process table can grow between reads. Retry with headroom,
            # bounded independently of the count returned by the driver.
            capacity = 16
            for _ in range(3):
                size = c.c_uint(capacity)
                rows = (record * capacity)()
                status = function(device, c.byref(size), rows)
                if status == 0 and size.value <= capacity:
                    return [(row.pid, row.used) for row in rows[: size.value]]
                # NVML_ERROR_INSUFFICIENT_SIZE
                if status != 7 or size.value > 4096:
                    return None
                capacity = min(4096, max(size.value + 8, capacity * 2))
            break
        return None
