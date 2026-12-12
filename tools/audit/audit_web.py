#!/usr/bin/env python3
"""Auditoría estática del frontend (Astro/TS/TSX) sin instalar dependencias.

Comprueba:
  imports   - imports relativos que no resuelven a archivo; paquetes externos
              que no están en package.json; imports sin uso
  dead      - exports que ningún archivo importa
  dupes     - funciones/constantes definidas con el mismo cuerpo en varios archivos

Uso: python3 audit_web.py <root> <subcomando>
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

EXTS = ["", ".ts", ".tsx", ".astro", ".js", ".mjs", ".css", ".json"]
INDEX = ["/index.ts", "/index.tsx", "/index.astro", "/index.js"]

IMPORT_RE = re.compile(
    r"^\s*import\s+(?:type\s+)?(?:(?P<clause>[\w*\s{},$]+?)\s+from\s+)?['\"](?P<src>[^'\"]+)['\"]",
    re.MULTILINE,
)
EXPORT_RE = re.compile(
    r"^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let|var|interface|type|enum)\s+(?P<name>\w+)",
    re.MULTILINE,
)
EXPORT_BRACE_RE = re.compile(r"^\s*export\s*\{(?P<names>[^}]*)\}", re.MULTILINE)


def resolve(src: str, base: Path, root: Path) -> Path | None:
    if not src.startswith("."):
        return None
    target = (base.parent / src).resolve()
    for ext in EXTS:
        candidate = Path(str(target) + ext) if ext else target
        if candidate.is_file():
            return candidate
    for idx in INDEX:
        candidate = Path(str(target) + idx)
        if candidate.is_file():
            return candidate
    return None


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    return text


def files_of(root: Path) -> list[Path]:
    out = []
    for pattern in ("*.ts", "*.tsx", "*.astro", "*.mjs"):
        out.extend(
            p
            for p in root.rglob(pattern)
            if p.is_file() and not {"node_modules", "dist", ".astro"}.intersection(p.parts)
        )
    return sorted(out)


def analyze(root: Path) -> tuple[dict[Path, set[str]], dict[Path, set[str]]]:
    """Devuelve (imports_por_archivo, exports_por_archivo)."""
    imports: dict[Path, set[str]] = {}
    exports: dict[Path, set[str]] = {}
    for f in files_of(root):
        raw = f.read_text(encoding="utf-8")
        text = strip_comments(raw)
        names: set[str] = set()
        for m in IMPORT_RE.finditer(text):
            clause = (m.group("clause") or "").strip()
            for part in clause.replace("{", "").replace("}", "").split(","):
                part = part.strip()
                if not part or part == "type":
                    continue
                part = re.sub(r"^type\s+", "", part)
                name = part.split(" as ")[-1].strip()
                if name and name != "*":
                    names.add(name)
        imports[f] = names
        found = {m.group("name") for m in EXPORT_RE.finditer(text)}
        for m in EXPORT_BRACE_RE.finditer(text):
            for part in m.group("names").split(","):
                part = part.strip().split(" as ")[-1].strip()
                if part:
                    found.add(part)
        exports[f] = found
    return imports, exports


def used_names(text: str) -> set[str]:
    return set(re.findall(r"\b[A-Za-z_$][\w$]*\b", text))


def cmd_imports(root: Path) -> None:
    pkg = json.loads((root / "package.json").read_text(encoding="utf-8"))
    deps = set(pkg.get("dependencies", {})) | set(pkg.get("devDependencies", {}))
    problems = []
    for f in files_of(root):
        text = strip_comments(f.read_text(encoding="utf-8"))
        rel = f.relative_to(root).as_posix()
        used = used_names(text)
        for m in IMPORT_RE.finditer(text):
            src = m.group("src")
            if src.startswith("."):
                if resolve(src, f, root) is None:
                    problems.append(f"[PATH] {rel}: import '{src}' no resuelve a ningún archivo")
            else:
                base = src.split("/")[0] if not src.startswith("@") else "/".join(src.split("/")[:2])
                if base not in deps:
                    problems.append(f"[PKG] {rel}: '{src}' no está en package.json")
            clause = (m.group("clause") or "").strip()
            if not clause or src.endswith(".css"):
                continue
            for part in clause.replace("{", "").replace("}", "").split(","):
                part = part.strip()
                if not part:
                    continue
                part = re.sub(r"^type\s+", "", part)
                name = part.split(" as ")[-1].strip()
                if name in {"*", ""}:
                    continue
                # uso: el nombre debe aparecer fuera de la propia línea de import
                body = text.replace(m.group(0), "")
                if not re.search(rf"\b{re.escape(name)}\b", body):
                    problems.append(f"[USE] {rel}: '{name}' importado de '{src}' y nunca usado")
    for p in problems:
        print(p)
    print(f"\n== web imports: {len(problems)} hallazgos ==")


def cmd_dead(root: Path) -> None:
    imports, exports = analyze(root)
    all_imported: set[str] = set()
    for names in imports.values():
        all_imported |= names
    print("== Exports sin importar en ningún archivo del frontend ==")
    n = 0
    for f, names in sorted(exports.items()):
        rel = f.relative_to(root).as_posix()
        for name in sorted(names):
            if name in {"default"}:
                continue
            if name not in all_imported:
                n += 1
                print(f"   {rel}: export {name}")
    print(f"\n   ({n} exports sin uso)")


def cmd_dupes(root: Path) -> None:
    funcs: dict[str, list[str]] = defaultdict(list)
    func_re = re.compile(
        r"(?:export\s+)?(?:async\s+)?function\s+(?P<name>\w+)\s*\([^)]*\)\s*\{",
    )
    for f in files_of(root):
        text = strip_comments(f.read_text(encoding="utf-8"))
        rel = f.relative_to(root).as_posix()
        for m in func_re.finditer(text):
            start = m.end() - 1
            depth = 0
            for i in range(start, len(text)):
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        body = text[start : i + 1]
                        break
            else:
                continue
            if body.count("\n") >= 8:
                norm = re.sub(r"\s+", " ", body)
                funcs[norm].append(f"{rel}: {m.group('name')}()")
    print("== Funciones con cuerpo idéntico (>=8 líneas) ==")
    n = 0
    for _fp, locs in sorted(funcs.items(), key=lambda kv: -len(kv[1])):
        if len(locs) > 1:
            n += 1
            print("  --")
            for l in locs:
                print("   ", l)
    print(f"   ({n} grupos)")


def main() -> None:
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    root = Path(sys.argv[1]).resolve()
    {"imports": cmd_imports, "dead": cmd_dead, "dupes": cmd_dupes}[sys.argv[2]](root)


if __name__ == "__main__":
    main()
