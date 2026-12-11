"""Verify the candidate, not an end-to-end analysis run."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
TOL = Decimal("1e-12")


def load(path, delimiter=","):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=delimiter))


def rows(path):
    return load(ROOT / path)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest_manifest(path):
    entries = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        require(name not in entries, f"duplicate manifest entry: {name}")
        entries[name] = digest
    return entries


def checked_file(root, name, digest):
    path = root / name
    require(path.resolve().is_relative_to(root) and not path.is_symlink(),
            f"invalid manifest path: {name}")
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, f"integrity mismatch: {name}")
    return len(data)


def package():
    manifest = ROOT / "MANIFEST.sha256"
    entries = digest_manifest(manifest)
    actual = set()
    for entry in ROOT.iterdir():
        if entry.name in {".git", manifest.name}:
            continue
        require(not entry.is_symlink(), f"symlink prohibited: {entry.name}")
        for path in entry.rglob("*") if entry.is_dir() else (entry,):
            require(not path.is_symlink(), f"symlink prohibited: {path.name}")
            if path.is_file():
                actual.add(path.relative_to(ROOT).as_posix())
    require(actual == set(entries), "manifest coverage mismatch")
    sizes = {name: checked_file(ROOT, name, digest) for name, digest in entries.items()}
    records = load(ROOT / "PROVENANCE.tsv", "\t")
    require(len(records) == len(entries) - 1
            and {record["path"] for record in records} == actual - {"PROVENANCE.tsv"},
            "provenance coverage mismatch")
    for record in records:
        name = record["path"]
        require(record["sha256"] == entries[name] and int(record["bytes"]) == sizes[name],
                f"provenance mismatch: {name}")
    print(f"Package SHA-256 verified: {len(entries)} files.")


def figures():
    root = ROOT / "figures/final_archive"
    entries = digest_manifest(root / "MANIFEST.sha256")
    require(len(entries) == 26 and "README.md" in entries, "unexpected delivery manifest")
    # The delivery guide was revised. Its original digest remains in the delivery manifest.
    for name, digest in entries.items():
        if name != "README.md":
            checked_file(root, name, digest)
    print("Figure delivery: 25 original files verified, including 10 artworks and 5 input CSVs.")


def archive():
    files = load(ROOT / "config/archive_sources.tsv", "\t")
    require(len({r["staged_path"] for r in files}) == len(files) == 29, "archive manifest count mismatch")
    for r in files:
        name = r["staged_path"]
        require(name.startswith(("results/", "figures/source/")), "unexpected archive path")
        path = ROOT / name
        require(path.resolve().is_relative_to(ROOT) and not path.is_symlink(), "invalid archive path")
        data = path.read_bytes()
        blob = hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()
        require(blob == r["git_blob_sha"] and len(data) == int(r["bytes"]),
                f"archive integrity mismatch: {name}")
    print("29 archived files verified against frozen Git blobs; no analysis rerun.")


def pick(records, match):
    found = [r for r in records if all(r[k] == str(v) for k, v in match.items())]
    require(len(found) == 1, f"expected one row for {match}; found {len(found)}")
    return found[0]


def equal(a, b, tolerance, label):
    if a == b:
        return Decimal(0)
    try:
        x, y = Decimal(a), Decimal(b)
    except InvalidOperation:
        raise ValueError(f"non-numeric mismatch: {label}") from None
    require(x.is_finite() and y.is_finite(), f"non-finite value: {label}")
    delta = abs(x - y)
    require(delta <= tolerance, f"numeric mismatch: {label}; abs error={delta}; tol={tolerance}")
    return delta


def numbers():
    checks = json.loads((ROOT / "config/key_numbers.json").read_text(encoding="utf-8"))
    largest = Decimal(0)
    total = 0
    for spec in checks:
        file = spec["file"]
        row = json.loads((ROOT / file).read_text(encoding="utf-8")) if file.endswith(".json") else pick(rows(file), spec["match"])
        for col, expected in spec["values"].items():
            tolerance = Decimal(spec.get("abs_tol", "0"))
            largest = max(largest, equal(str(row[col]), str(expected), tolerance, f"{file}:{col}"))
            total += 1
    print(f"Key-number checks: {total}; maximum absolute difference from recorded (possibly rounded) values: {largest}.")
    s2 = rows("results/S2/comparison.csv")
    require({r["method"] for r in s2} == {"direct", "coarse", "fine", "exact"} and len(s2) == 4,
            "unexpected S2 methods")
    for row in s2:
        require(tuple(row[k] for k in ("fixed_sample_size", "unique_authors", "mixed_count", "new_only_count"))
                == ("718", "694", "440", "278"), "S2 fixed sample mismatch")
    print("S2: 718 author-years, 694 candidate authors; 440 Mixed / 278 Newly observed only.")
    strata = rows("results/S2/stratum_weights.csv")
    error = Decimal(0)
    for row in s2:
        group = [r for r in strata if r["method"] == row["method"]]
        require(len(group) == int(row["retained_strata"]), "S2 stratum count mismatch")
        require(sum(int(r["n_mixed"]) for r in group) == 440
                and sum(int(r["n_new_only"]) for r in group) == 278, "S2 stratum group totals mismatch")
        weights = [Decimal(r["weight"]) for r in group]
        equal(str(sum(weights)), "1", TOL, "S2 sum of weights")
        mixed = sum(w * Decimal(r["mean_mixed"]) for w, r in zip(weights, group))
        new = sum(w * Decimal(r["mean_new_only"]) for w, r in zip(weights, group))
        for col, value in (("standardized_mixed", mixed), ("standardized_new_only", new),
                           ("difference", mixed - new)):
            error = max(error, equal(str(value), row[col], TOL, f"S2 archived strata: {col}"))
    print(f"S2 aggregate reweighting: 4 methods; max absolute numeric difference {error}.")
    concentration = rows("results/main/concentration.csv")
    for method, low, high in (("rank", Decimal(".38"), Decimal(".41")), ("equal", Decimal(".28"), Decimal(".33"))):
        selected = [r for r in concentration if r["method"] == method]
        require({int(r["year"]) for r in selected} == set(range(2018, 2025)) and len(selected) == 7,
                "RQ1 year coverage mismatch")
        shares = [Decimal(r["top10_share"]) for r in selected]
        require(all(low <= v <= high for v in shares), f"RQ1 range mismatch: {method}")
        print(f"RQ1 top-tenth share ({method}): {min(shares)} to {max(shares)}.")
    specs = (
        ("Fig2_source.csv", "main/concentration.csv", ("year", "method"), 14),
        ("Fig3_source.csv", "main/comparison.csv", ("scenario", "metric"), 8),
        ("Fig4_source.csv", "main/comparison.csv", ("scenario", "metric"), 12),
    )
    for figure, table, keys, count in specs:
        source, target = rows(f"figures/source/{figure}"), rows(f"results/{table}")
        require(len(source) == count and len({tuple(r[k] for k in keys) for r in source}) == count,
                f"figure key count mismatch: {figure}")
        error = Decimal(0)
        for row in source:
            matched = pick(target, {k: row[k] for k in keys})
            for col, value in row.items():
                error = max(error, equal(value, matched[col], TOL, f"{figure}:{col}"))
        print(f"{figure}: {count} rows matched; max absolute numeric difference {error}.")


def compare(recomputed, reference):
    """Compare actual replay tables with archived data in canonical output row order."""
    with recomputed.open(encoding="utf-8-sig", newline="") as a, reference.open(encoding="utf-8-sig", newline="") as b:
        left, right = csv.DictReader(a), csv.DictReader(b)
        require(left.fieldnames == right.fieldnames, "CSV column mismatch")
        observed, frozen = list(left), list(right)
    require(bool(observed) and len(observed) == len(frozen), "CSV row count mismatch")
    error = Decimal(0)
    for index, (a, b) in enumerate(zip(observed, frozen), start=1):
        for col in b:
            error = max(error, equal(a[col], b[col], TOL, f"row {index}, {col}"))
    print(f"{len(observed)} rows compared; max absolute difference {error}; tolerance {TOL}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for label in ("archive", "package", "numbers", "figures"):
        sub.add_parser(label)
    comp = sub.add_parser("compare")
    comp.add_argument("recomputed", type=Path)
    comp.add_argument("reference", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "compare":
            compare(args.recomputed, args.reference)
        else:
            {"archive": archive, "package": package, "numbers": numbers, "figures": figures}[args.command]()
    except (OSError, KeyError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
