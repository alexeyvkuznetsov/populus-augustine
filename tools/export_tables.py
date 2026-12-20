"""Export the five archived CSV tables from the offline dashboard.

This is a lossless export of the selected fields in the saved results.
The two notebooks contain the independent analysis from the Word2Vec model.
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import csv
import io
import json
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "html" / "populus_augustine.html"
OUTPUT = ROOT / "data"


def read_snapshot():
    _, marker, payload = HTML.read_text(encoding="utf-8").partition("const D=")
    if not marker:
        raise ValueError(f"No data block in {HTML}")
    data, _ = json.JSONDecoder().raw_decode(payload)
    if len(data["words"]) != 232 or len(data["ct"]) != 18:
        raise ValueError("Unexpected vocabulary size for v1.0.0")
    return data


def tables(data):
    nodes = data["words"]
    targets = data["ct"]
    freq = data["freq"]
    communities = dict(zip(nodes, data["cs"], strict=True))
    edges = [(nodes[i], nodes[j], s) for i, j, s in data["edges"] if s >= 0.47]
    if len(edges) != 1397 or len(set(communities.values())) != 8:
        raise ValueError("Unexpected network for v1.0.0")
    degree = dict.fromkeys(nodes, 0)
    for a, b, _ in edges:
        degree[a] += 1
        degree[b] += 1
    yield "nodes", [
        ("lemma", "frequency", "is_target", "leiden_community", "degree"),
        *((w, freq[w], int(w in targets), communities[w], degree[w]) for w in nodes),
    ]
    yield "edges", [
        ("lemma_a", "lemma_b", "cosine"),
        *((a, b, f"{s:.7f}") for a, b, s in edges),
    ]
    neighbors = [("target", "rank", "neighbor", "frequency", "cosine", "reverse_rank", "mark")]
    for w in targets:
        for i, (z, s, r) in enumerate(data["nearest"][w][:15], 1):
            symbol = data["gl"][z][:1]
            neighbors.append((w, i, z, freq[z], f"{s:.7f}", r, symbol if symbol in ("*", "†") else ""))
    yield "neighbors_15", neighbors
    pairs = [("lemma_a", "lemma_b", "cosine", "rank_b_for_a", "rank_a_for_b")]
    runs = [("lemma_a", "lemma_b", "n_neighbors", "threshold", "nodes", "edges",
             "same_community", "total_runs")]
    for i, j in combinations(range(len(targets)), 2):
        a, b = targets[i], targets[j]
        s, rank_b = data["pairs"][a][j]
        _, rank_a = data["pairs"][b][i]
        pairs.append((a, b, f"{s:.7f}", rank_b, rank_a))
        for n in ("10", "15", "20"):
            size, links, theta = data["counts"][n]
            partitions = data["runs"][n]
            same = sum(row[i] == row[j] for row in partitions)
            runs.append((a, b, n, f"{theta:.2f}", size, links, same, len(partitions)))
    yield "target_pairs", pairs
    yield "leiden_runs", runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare existing tables without writing")
    args = parser.parse_args()
    if not args.check:
        OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, rows in tables(read_snapshot()):
        path = OUTPUT / f"{name}.csv"
        buf = io.StringIO(newline="")
        csv.writer(buf, lineterminator="\n").writerows(rows)
        if args.check:
            if path.read_text(encoding="utf-8-sig") != buf.getvalue():
                raise SystemExit(f"Data mismatch: {path}")
        else:
            path.write_bytes(buf.getvalue().encode("utf-8-sig"))
        print(f"{path.name}: {len(rows) - 1} rows")


if __name__ == "__main__":
    main()
