"""Acoplamento pela Main Sequence.

Régua do desafio: cada módulo .py de um diretório (exceto __init__.py) é um
componente. Uma dependência é um import que resolve para outro componente.
Bibliotecas externas e da biblioteca padrão não entram. Ca é quantos
componentes importam este; Ce é quantos este importa. I = Ce / (Ce + Ca),
ou 0 quando os dois são zero. A é o número de classes que herdam de
typing.Protocol ou abc.ABC dividido pelo total de classes, ou 0 se não há
classes. D = |A + I - 1|. Valores arredondados para 2 casas.

Uso:
    python metrics/coupling.py app/helpdesk metrics/results/main
"""

from __future__ import annotations

import ast
import csv
import sys
from pathlib import Path

ABSTRACT_ROOTS = {
    ("typing", "Protocol"),
    ("typing_extensions", "Protocol"),
    ("abc", "ABC"),
    ("abc", "ABCMeta"),
}


def component_ids(root: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for path in sorted(root.rglob("*.py")):
        if path.name == "__init__.py":
            continue
        relative = path.relative_to(root).with_suffix("")
        found[".".join(relative.parts)] = path
    return found


def _dotted_name(expr: ast.AST) -> str | None:
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        prefix = _dotted_name(expr.value)
        if prefix is None:
            return None
        return f"{prefix}.{expr.attr}"
    return None


def _package_of(module_id: str) -> list[str]:
    parts = module_id.split(".")
    return parts[:-1]


def _join(parts: list[str]) -> str:
    return ".".join(part for part in parts if part)


def _imported_modules(module_id: str, tree: ast.AST) -> set[str]:
    """Caminhos de módulo citados pelos imports, já com relativos resolvidos."""
    package = _package_of(module_id)
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            base: list[str] = []
            if node.level:
                climb = node.level - 1
                if climb > len(package):
                    continue
                base = package[: len(package) - climb]
            module_parts = node.module.split(".") if node.module else []
            stem = _join(base + module_parts)
            if stem:
                found.add(stem)
            for alias in node.names:
                if alias.name == "*":
                    continue
                found.add(_join((base + module_parts + [alias.name])))
    return {item for item in found if item}


def _matches_component(imported: str, components: set[str], root_name: str) -> str | None:
    candidates = [imported]
    prefix = f"{root_name}."
    if imported.startswith(prefix):
        candidates.append(imported[len(prefix):])
    # O mais específico que for um componente (adapters.gateway antes de adapters).
    matches = [item for item in candidates if item in components]
    if not matches:
        return None
    return max(matches, key=len)


def _bound_names(tree: ast.AST) -> dict[str, tuple[str, str]]:
    """Nomes locais que apontam para Protocol/ABC, por import direto."""
    bound: dict[str, tuple[str, str]] = {}
    for node in tree.body if isinstance(tree, ast.Module) else []:
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name
                bound.setdefault(local, ("module", alias.name))
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for alias in node.names:
                local = alias.asname or alias.name
                bound[local] = ("attr", f"{node.module}.{alias.name}")
    resolved: dict[str, tuple[str, str]] = {}
    for local, (kind, target) in bound.items():
        if kind == "module":
            resolved[local] = ("module", target)
        else:
            module, _, name = target.rpartition(".")
            resolved[local] = (module, name)
    return resolved


def _is_abstract_base(expr: ast.AST, names: dict[str, tuple[str, str]]) -> bool:
    if isinstance(expr, ast.Name):
        found = names.get(expr.id)
        if found is None:
            return False
        return found in ABSTRACT_ROOTS
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        owner = names.get(expr.value.id)
        if owner and owner[0] == "module":
            return (owner[1], expr.attr) in ABSTRACT_ROOTS
    return False


def abstraction(tree: ast.AST) -> float:
    classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
    if not classes:
        return 0.0
    names = _bound_names(tree)
    abstract = sum(1 for node in classes if any(_is_abstract_base(base, names) for base in node.bases))
    return abstract / len(classes)


def measure(root: Path) -> list[dict[str, float | str]]:
    files = component_ids(root)
    components = set(files)
    root_name = root.name
    trees = {module: ast.parse(path.read_text(encoding="utf-8"), filename=str(path)) for module, path in files.items()}
    efferent: dict[str, set[str]] = {module: set() for module in components}
    for module, tree in trees.items():
        for imported in _imported_modules(module, tree):
            match = _matches_component(imported, components, root_name)
            if match is not None and match != module:
                efferent[module].add(match)
    afferent: dict[str, set[str]] = {module: set() for module in components}
    for module, deps in efferent.items():
        for dep in deps:
            afferent[dep].add(module)

    rows = []
    for module in sorted(components):
        ca = len(afferent[module])
        ce = len(efferent[module])
        instability = 0.0 if ca + ce == 0 else ce / (ca + ce)
        abstractness = abstraction(trees[module])
        distance = abs(abstractness + instability - 1)
        rows.append({
            "component": module,
            "ca": ca,
            "ce": ce,
            "i": round(instability, 2),
            "a": round(abstractness, 2),
            "d": round(distance, 2),
        })
    return rows


def write_csv(rows: list[dict[str, float | str]], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["component", "ca", "ce", "i", "a", "d"])
        writer.writeheader()
        for row in rows:
            writer.writerow({
                "component": row["component"],
                "ca": row["ca"],
                "ce": row["ce"],
                "i": f"{row['i']:.2f}",
                "a": f"{row['a']:.2f}",
                "d": f"{row['d']:.2f}",
            })


def write_chart(rows: list[dict[str, float | str]], destination: Path, title: str) -> None:
    import os
    import tempfile

    os.environ.setdefault("MPLCONFIGDIR", tempfile.mkdtemp(prefix="mpl-coupling-"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    figure, axes = plt.subplots(figsize=(8.2, 7.2))
    axes.add_patch(Rectangle((0, 0), 0.5, 0.5, color="#f6d5d5", zorder=0, label="Zona de dor"))
    axes.plot([0, 1], [1, 0], color="#1f4b99", linewidth=1.5, label="Main Sequence (A + I = 1)", zorder=1)
    xs = [float(row["i"]) for row in rows]
    ys = [float(row["a"]) for row in rows]
    axes.scatter(xs, ys, s=42, color="#1b1b1b", zorder=2)
    for row in rows:
        axes.annotate(
            str(row["component"]),
            (float(row["i"]), float(row["a"])),
            textcoords="offset points",
            xytext=(6, 4),
            fontsize=8,
        )
    axes.set_xlim(-0.05, 1.05)
    axes.set_ylim(-0.05, 1.05)
    axes.set_xlabel("Instabilidade (I)")
    axes.set_ylabel("Abstração (A)")
    axes.set_title(title)
    axes.set_aspect("equal", adjustable="box")
    axes.legend(loc="upper right", frameon=False)
    axes.grid(True, linewidth=0.4, alpha=0.5)
    figure.tight_layout()
    destination.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(destination, dpi=140)
    plt.close(figure)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("uso: python metrics/coupling.py <pasta helpdesk> <prefixo de saída>", file=sys.stderr)
        return 2
    root = Path(argv[1]).resolve()
    prefix = Path(argv[2])
    if not root.is_dir():
        print(f"pasta não encontrada: {root}", file=sys.stderr)
        return 2
    rows = measure(root)
    write_csv(rows, prefix.with_suffix(".csv"))
    write_chart(rows, prefix.with_suffix(".png"), f"Main Sequence — {prefix.stem}")
    pain = [
        row["component"]
        for row in rows
        if float(row["a"]) < 0.5 and float(row["i"]) < 0.5 and float(row["d"]) >= 0.5
    ]
    print(f"{len(rows)} componentes -> {prefix.with_suffix('.csv')}")
    if pain:
        print("zona de dor:", ", ".join(str(item) for item in pain))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
