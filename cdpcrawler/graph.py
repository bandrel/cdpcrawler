from __future__ import annotations

import shutil
import sys
from pathlib import Path


def creategraph(inputfile: str | Path, outputfile: str | Path) -> None:
    """Render a neighbor graph from an xlsx workbook to ``outputfile`` (PNG)."""
    if shutil.which("dot") is None:
        raise RuntimeError(
            "graphviz `dot` binary not found on PATH. Install graphviz "
            "(https://graphviz.org/download/) to generate graphs."
        )
    try:
        import openpyxl
        import pydot
    except ImportError as exc:
        raise RuntimeError(
            "Graphing requires `pydot` and `openpyxl`. Install with: "
            "pip install 'cdpcrawler[graph]'"
        ) from exc

    wb = openpyxl.load_workbook(str(inputfile), read_only=True)
    ws = wb["Neighbors"]
    graph = pydot.Dot(graph_type="graph", layout="fdp")
    added_nodes: set[str] = set()
    for row in ws.iter_rows(min_row=2):
        name = row[0].value
        if name and name not in added_nodes:
            graph.add_node(pydot.Node(name, style="Filled", fillcolor="gray"))
            added_nodes.add(name)

    existing_edges: set[tuple[str, str]] = set()
    for row in ws.iter_rows(min_row=2):
        left, right = row[0].value, row[2].value
        if not left or not right:
            continue
        key = tuple(sorted((left, right)))
        if key in existing_edges:
            continue
        existing_edges.add(key)
        graph.add_edge(pydot.Edge(left, right))
    graph.write_png(str(outputfile))


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: gengraph <input.xlsx> <output.png>", file=sys.stderr)
        return 2
    creategraph(sys.argv[1], sys.argv[2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
