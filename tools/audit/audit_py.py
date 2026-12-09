#!/usr/bin/env python3
"""Auditoría estática sin dependencias externas (solo stdlib).

Subcomandos:
  imports   - resolución de referencias de imports, símbolos inexistentes,
              imports sin uso, imports circulares, módulos externos desconocidos
  dupes     - funciones/métodos duplicados, constantes duplicadas, rutas duplicadas
  dead      - funciones/clases sin referencias
  routes    - inventario de rutas (método + path) por módulo

Uso:
  python3 audit_py.py <root> <subcomando> [--scope p1,p2,...]
"""
from __future__ import annotations

import ast
import sys
from collections import defaultdict
from pathlib import Path

THIRD_PARTY = {
    "fastapi", "pydantic", "sqlalchemy", "alembic", "jinja2", "weasyprint",
    "httpx", "structlog", "argon2", "jose", "jwt", "phonenumbers", "boto3",
    "botocore", "dotenv", "pytest", "anyio", "starlette", "uvicorn",
    "email_validator", "bleach", "cryptography", "PIL", "numpy", "pandas",
    "itsdangerous", "passlib", "greenlet", "asyncpg", "psycopg2", "psycopg",
    "aiosmtplib", "sentry_sdk", "openai", "anthropic", "litellm",
    "google", "groq", "orjson", "ujson", "yaml", "toml", "click", "typer",
    "python_magic", "magic", "slugify", "dateutil", "babel", "markdown",
    "resend", "types", "mcp", "pytest_asyncio", "pytest_cov", "faker",
    "freezegun", "respx", "time_machine", "aiohttp", "openpyxl", "segno",
    "phonenumbers", "weasyprint", "multipart", "alembic",
}
FUTURE_OK = {"annotations", "barry_as_FLUFL", "generator_stop"}
STDLIB = set(sys.stdlib_module_names)


def norm(p: Path, root: Path) -> str:
    return p.relative_to(root).as_posix()


def module_name(p: Path, backend_root: Path) -> str:
    rel = p.relative_to(backend_root).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else p.stem


def collect_files(root: Path, scope: list[str]) -> list[Path]:
    out = []
    for f in sorted(root.rglob("*.py")):
        if ".git" in f.parts:
            continue
        rel = norm(f, root)
        if scope and not any(rel.startswith(s) for s in scope):
            continue
        out.append(f)
    return out


class FileIndex:
    def __init__(self, root: Path, files: list[Path]):
        self.root = root
        self.backend_root = root / "backend"
        self.files = files
        self.trees: dict[Path, ast.Module] = {}
        self.by_module: dict[str, Path] = {}
        self.symbols: dict[str, set[str]] = {}
        for f in files:
            try:
                tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
            except SyntaxError as e:
                print(f"[SYNTAX] {norm(f, root)}: {e}")
                continue
            self.trees[f] = tree
            if f.is_relative_to(self.backend_root):
                mod = module_name(f, self.backend_root)
                self.by_module[mod] = f
                self.symbols[mod] = self.top_symbols(tree)

    @staticmethod
    def top_symbols(tree: ast.Module) -> set[str]:
        names: set[str] = set()
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    for n in ast.walk(t):
                        if isinstance(n, ast.Name):
                            names.add(n.id)
            elif isinstance(node, ast.AnnAssign):
                if isinstance(node.target, ast.Name):
                    names.add(node.target.id)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for a in node.names:
                    names.add(a.asname or a.name.split(".")[0])
        return names

    def resolve(self, node: ast.ImportFrom, current: Path) -> str | None:
        if not current.is_relative_to(self.backend_root):
            return None  # fuera de backend/ (scripts de diseño, etc.)
        cur_mod = module_name(current, self.backend_root)
        if current.name == "__init__.py":
            pkg = cur_mod.split(".") if cur_mod else []
        else:
            pkg = cur_mod.split(".")[:-1]
        if node.level:
            if node.level > len(pkg) + 1:
                return None
            pkg = pkg[: len(pkg) - (node.level - 1)] if node.level > 1 else pkg
            if node.level > len(pkg):
                return None
        parts = list(pkg) + (node.module.split(".") if node.module else [])
        return ".".join(parts) if parts else None


def used_names_of(tree: ast.AST, strings: bool = True) -> set[str]:
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            used.add(node.attr)
            n = node
            while isinstance(n, ast.Attribute):
                n = n.value
            if isinstance(n, ast.Name):
                used.add(n.id)
        elif isinstance(node, ast.Constant) and strings and isinstance(node.value, str):
            for word in "".join(ch if (ch.isalnum() or ch == "_") else " " for ch in node.value).split():
                if word.isidentifier():
                    used.add(word)
    return used


def cmd_imports(root: Path, scope: list[str]) -> None:
    idx = FileIndex(root, collect_files(root, scope))
    problems: list[str] = []
    graph: dict[str, set[str]] = defaultdict(set)
    used: dict[Path, set[str]] = {f: used_names_of(t) for f, t in idx.trees.items()}

    project_tops = {m.split(".")[0] for m in idx.by_module}

    for f, tree in sorted(idx.trees.items()):
        rel = norm(f, root)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    base = a.name.split(".")[0]
                    if base in STDLIB or base in THIRD_PARTY:
                        continue
                    if a.name not in idx.by_module and base not in project_tops:
                        problems.append(f"[IMPORT-MOD] {rel}: import '{a.name}' no resuelve")
                    if f.name != "__init__.py" and (a.asname or base) not in used[f]:
                        problems.append(f"[IMPORT-USE] {rel}: '{a.name}' importado y nunca usado")
            elif isinstance(node, ast.ImportFrom):
                target = idx.resolve(node, f)
                if node.level and target is None:
                    problems.append(f"[IMPORT-REL] {rel}: from {'.' * node.level}{node.module or ''} no resuelve")
                    continue
                if target in idx.by_module:
                    if f.name != "__init__.py":
                        graph[module_name(f, idx.backend_root)].add(target)
                    for a in node.names:
                        if a.name == "*":
                            continue
                        if a.name not in idx.symbols[target]:
                            if f"{target}.{a.name}" not in idx.by_module:
                                problems.append(
                                    f"[SYM] {rel}:{node.lineno}: from {target} import '{a.name}' — el símbolo no existe"
                                )
                else:
                    if node.level:
                        problems.append(f"[IMPORT-REL] {rel}:{node.lineno}: from {'.' * node.level}{node.module or ''} import ... no resuelve")
                    else:
                        base = (node.module or "").split(".")[0]
                        if base and base not in STDLIB and base not in THIRD_PARTY and base not in project_tops:
                            problems.append(f"[IMPORT-MOD] {rel}: from '{node.module}' import ... no resuelve")
                if node.module == "__future__":
                    continue
                for a in node.names:
                    nm = a.asname or a.name
                    if f.name != "__init__.py" and nm not in used[f]:
                        problems.append(f"[IMPORT-USE] {rel}: '{nm}' (de '{node.module}') nunca usado")

    for comp in tarjan(graph):
        if len(comp) > 1:
            problems.append("[CICLO] " + " <-> ".join(sorted(comp)))

    for p in problems:
        print(p)
    print(f"\n== imports: {len(problems)} hallazgos ==")


def tarjan(graph: dict[str, set[str]]) -> list[list[str]]:
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    comps: list[list[str]] = []
    counter = [0]

    def strong(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in graph.get(v, ()):
            if w not in index:
                strong(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on.discard(w)
                comp.append(w)
                if w == v:
                    break
            comps.append(comp)

    for v in list(graph):
        if v not in index:
            strong(v)
    return comps


def router_prefixes(tree: ast.Module) -> dict[str, str]:
    """Variable -> prefix del APIRouter, para distinguir prefijos de rol."""
    out: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            call = node.value
            is_router = (
                isinstance(call.func, ast.Attribute) and call.func.attr == "APIRouter"
            ) or (isinstance(call.func, ast.Name) and call.func.id == "APIRouter")
            if not is_router:
                continue
            prefix = ""
            for kw in call.keywords:
                if kw.arg == "prefix" and isinstance(kw.value, ast.Constant):
                    prefix = str(kw.value.value)
            for t in node.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = prefix
    return out


def route_of(dec: ast.Call, prefixes: dict[str, str]) -> tuple[str, str] | None:
    if not (isinstance(dec.func, ast.Attribute) and dec.func.attr in {"get", "post", "put", "patch", "delete", "websocket"}):
        return None
    if not (dec.args and isinstance(dec.args[0], ast.Constant)):
        return None
    prefix = ""
    if isinstance(dec.func.value, ast.Name):
        prefix = prefixes.get(dec.func.value.id, dec.func.value.id + ":")
    return dec.func.attr.upper(), f"{prefix}{dec.args[0].value}"


def cmd_dupes(root: Path, scope: list[str]) -> None:
    idx = FileIndex(root, collect_files(root, scope))
    funcs: dict[str, list[str]] = defaultdict(list)
    consts: dict[str, list[str]] = defaultdict(list)
    routes: dict[str, list[str]] = defaultdict(list)

    for f, tree in sorted(idx.trees.items()):
        rel = norm(f, root)
        prefixes = router_prefixes(tree)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if len(node.body) >= 3:
                    fp = ast.dump(ast.Module(body=node.body, type_ignores=[]))
                    funcs[fp].append(f"{rel}:{node.lineno} {node.name}()")
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call):
                        rt = route_of(dec, prefixes)
                        if rt is not None:
                            key = f"{rt[0]} {rt[1]}"
                            routes[key].append(f"{rel}:{node.lineno} {node.name}")
            if isinstance(node, ast.Assign) and isinstance(node.value, (ast.List, ast.Dict, ast.Set)):
                tgt = node.targets[0].id if isinstance(node.targets[0], ast.Name) else "?"
                consts[ast.dump(node.value)].append(f"{rel}:{node.lineno} {tgt}")
            elif isinstance(node, ast.AnnAssign) and isinstance(node.value, (ast.List, ast.Dict, ast.Set)):
                tgt = node.target.id if isinstance(node.target, ast.Name) else "?"
                consts[ast.dump(node.value)].append(f"{rel}:{node.lineno} {tgt}")

    print("== Funciones/métodos con cuerpo idéntico (>=3 sentencias) ==")
    n = 0
    for _fp, locs in sorted(funcs.items(), key=lambda kv: -len(kv[1])):
        if len(locs) > 1:
            n += 1
            print("  --")
            for l in locs:
                print("   ", l)
    print(f"   ({n} grupos)\n")

    print("== Listas/dicts/constantes idénticos ==")
    n = 0
    for _fp, locs in sorted(consts.items(), key=lambda kv: -len(kv[1])):
        if len(locs) > 1:
            n += 1
            print("  --")
            for l in locs:
                print("   ", l)
    print(f"   ({n} grupos)\n")

    print("== Rutas duplicadas (método + prefijo + path) ==")
    n = 0
    for key, locs in sorted(routes.items()):
        uniq = sorted(set(locs))
        if len(uniq) > 1:
            n += 1
            print(f"   {key}: {uniq}")
    print(f"   ({n} rutas duplicadas)")


def cmd_dead(root: Path, scope: list[str]) -> None:
    # índice completo del proyecto (el uso puede venir de otra fase);
    # --scope solo filtra qué archivos se reportan
    idx = FileIndex(root, collect_files(root, []))
    used: dict[Path, set[str]] = {f: used_names_of(t) for f, t in idx.trees.items()}
    print("== Definiciones top-level sin referencia en el proyecto ==")
    n = 0
    for f, tree in sorted(idx.trees.items()):
        rel = norm(f, root)
        if scope and not any(rel.startswith(s) for s in scope):
            continue
        if f.name == "__init__.py":
            continue
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            name = node.name
            if name.startswith("_"):
                continue
            # alembic invoca upgrade/downgrade por nombre; pytest invoca test_*
            if "/alembic/versions/" in rel and name in {"upgrade", "downgrade"}:
                continue
            if rel.startswith("backend/tests/") and name.startswith("test_"):
                continue
            routed = any(
                isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
                and d.func.attr in {"get", "post", "put", "patch", "delete", "websocket"}
                for d in node.decorator_list
            )
            if routed:
                continue
            # pytest invoca los fixtures por nombre (`@pytest.fixture(...)` incluido)
            if rel.startswith("backend/tests/") and any(
                (isinstance(d, ast.Name) and d.id in {"fixture", "parametrize", "hookimpl"})
                or (isinstance(d, ast.Attribute) and d.attr in {"fixture", "parametrize"})
                or (
                    isinstance(d, ast.Call)
                    and (
                        (isinstance(d.func, ast.Name) and d.func.id in {"fixture", "parametrize"})
                        or (isinstance(d.func, ast.Attribute) and d.func.attr in {"fixture", "parametrize"})
                    )
                )
                for d in node.decorator_list
            ):
                continue
            other_use = any(
                name in used[of]
                for of in used
                if of != f
            )
            if not other_use:
                local = name_used_outside(tree, node, name)
                if not local:
                    n += 1
                    print(f"   {rel}:{node.lineno} {type(node).__name__} {name}")
    print(f"\n   ({n} definiciones sin uso aparente)")


def name_used_outside(tree: ast.Module, defnode: ast.AST, name: str) -> bool:
    for node in ast.walk(tree):
        if node is defnode:
            continue
        if isinstance(node, ast.Name) and node.id == name:
            return True
        if isinstance(node, ast.Attribute) and node.attr == name:
            return True
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and name in node.value:
            return True
    return False


def cmd_routes(root: Path, scope: list[str]) -> None:
    idx = FileIndex(root, collect_files(root, scope))
    rows = []
    for f, tree in sorted(idx.trees.items()):
        rel = norm(f, root)
        prefixes = router_prefixes(tree)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call):
                        rt = route_of(dec, prefixes)
                        if rt is not None:
                            rows.append((rel, rt[0], rt[1], node.name, node.lineno))
    for rel, m, p, fn, ln in rows:
        print(f"  {m:6} {p:55} {rel}:{ln} {fn}")
    print(f"\n   ({len(rows)} rutas)")


def main() -> None:
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    root = Path(sys.argv[1]).resolve()
    cmd = sys.argv[2]
    scope: list[str] = []
    argv = sys.argv[3:]
    for i, a in enumerate(argv):
        if a == "--scope":
            scope = argv[i + 1].split(",")
    {
        "imports": cmd_imports,
        "dupes": cmd_dupes,
        "dead": cmd_dead,
        "routes": cmd_routes,
    }[cmd](root, scope)


if __name__ == "__main__":
    main()
