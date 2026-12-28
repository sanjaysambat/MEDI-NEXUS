"""
Read-only inspection script for Alembic migrations.
Scans the alembic/versions directory, loads revision and down_revision,
and checks the complete chain order without executing any SQL or touching PostgreSQL.
"""

import ast
from pathlib import Path

VERSIONS_DIR = Path(__file__).resolve().parent / "alembic" / "versions"


def inspect_migrations():
    print("=" * 65)
    print(" MediNexus AI — Migration Chain Integrity Review")
    print("=" * 65)
    print(f" Directory: {VERSIONS_DIR}")

    migrations = []
    for f in sorted(VERSIONS_DIR.glob("*.py")):
        if f.name.startswith("__"):
            continue
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"))
            rev, down_rev = None, None
            for node in tree.body:
                # Standard assignment: revision = "0001"
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            if target.id == "revision" and isinstance(node.value, ast.Constant):
                                rev = node.value.value
                            elif target.id == "down_revision" and isinstance(node.value, ast.Constant):
                                down_rev = node.value.value
                # Type-annotated assignment: revision: str = "0008"
                elif isinstance(node, ast.AnnAssign):
                    if isinstance(node.target, ast.Name):
                        if node.target.id == "revision" and isinstance(node.value, ast.Constant):
                            rev = node.value.value
                        elif node.target.id == "down_revision" and isinstance(node.value, ast.Constant):
                            down_rev = node.value.value
            migrations.append({
                "filename": f.name,
                "revision": rev,
                "down_revision": down_rev
            })
        except Exception as e:
            print(f"[!] Error reading {f.name}: {e}")

    print(f" Total Migration Files Found: {len(migrations)}\n")
    print(f"{'#':<3} {'Revision ID':<26} {'Down Revision':<26} {'Filename'}")
    print("-" * 80)
    for i, m in enumerate(migrations, 1):
        print(f"{i:<3} {str(m['revision']):<26} {str(m['down_revision']):<26} {m['filename']}")

    # Validate chain continuity
    print("\n[*] Validating linear continuity...")
    rev_map = {m["revision"]: m for m in migrations}
    heads = [m for m in migrations if not any(other["down_revision"] == m["revision"] for other in migrations)]
    roots = [m for m in migrations if m["down_revision"] is None]

    print(f"    Root migration(s):  {[r['revision'] for r in roots]}")
    print(f"    Head migration(s):  {[h['revision'] for h in heads]}")

    # Check for broken links
    broken = False
    for m in migrations:
        down = m["down_revision"]
        if down is not None and down not in rev_map:
            print(f"[!] BROKEN LINK: {m['filename']} (rev: {m['revision']}) references non-existent down_revision '{down}'")
            broken = True

    if not broken and len(heads) == 1 and len(roots) == 1:
        print("[+] SUCCESS: Migration chain forms a 100% valid, continuous, single-branch sequence!")
    else:
        print("[!] Warning: Chain validation issues detected.")
    print("=" * 65)


if __name__ == "__main__":
    inspect_migrations()
