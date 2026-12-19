"""Build the auditable, plain Python 3.6 script from the reporter's source modules.

Only explicit top-level imports from probes.* are inlined, in dependency order.
The result needs neither a module loader nor a writable installation directory.
"""

import ast
import sys
from pathlib import Path

REPORTER_HEADER = b"# ClusterLens Node Reporter (Python 3.6+, standard library)\n"


def _definitions(node):
    if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        yield node.name
    elif isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            for item in ast.walk(target):
                if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store):
                    yield item.id


def reporter_bytes(project):
    root = Path(project) / "node_reporter"
    source = root / "python"
    if any(p.is_symlink() for p in (root, source, source / "probes")):
        raise ValueError("上报程序不允许符号链接")
    sections, symbols = {}, {}
    visiting = set()

    def include(name):
        if name in sections:
            return
        if name in visiting:
            raise ValueError("上报程序模块循环依赖：" + name)
        visiting.add(name)
        path = source / (name.replace(".", "/") + ".py")
        if path.is_symlink():
            raise ValueError("上报程序不允许符号链接")
        code = path.read_text(encoding="utf-8")
        lines = code.splitlines(keepends=True)
        for node in ast.parse(code, filename=str(path), feature_version=(3, 6)).body:
            if isinstance(node, ast.ImportFrom) and (node.level or not node.module):
                raise ValueError("上报程序需要使用绝对导入")
            if isinstance(node, ast.ImportFrom) and node.module.startswith("probes."):
                if node.module.count(".") != 1:
                    raise ValueError("上报程序仅支持单层 probes 模块")
                include(node.module)
                for alias in node.names:
                    if alias.asname or symbols.get(alias.name) != node.module:
                        raise ValueError("上报程序模块导入无效：" + alias.name)
                for i in range(node.lineno - 1, node.end_lineno):
                    lines[i] = ""
            for key in _definitions(node):
                if key in symbols:
                    raise ValueError("上报程序模块名称冲突：" + key)
                symbols[key] = name
        sections[name] = "# --- " + name + " ---\n" + "".join(lines).rstrip()
        visiting.remove(name)

    include("reporter")
    script = "\n\n\n".join(sections.values()) + "\n"
    for node in ast.walk(ast.parse(script, feature_version=(3, 6))):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.ImportFrom) and (node.level or not node.module):
                raise ValueError("上报程序需要使用绝对导入")
            modules = (
                [n.name for n in node.names]
                if isinstance(node, ast.Import)
                else [node.module]
            )
            if any(m.split(".")[0] not in sys.stdlib_module_names for m in modules):
                raise ValueError("发布的上报程序只能依赖标准库")
    return REPORTER_HEADER + script.encode("utf-8")
