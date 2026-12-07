"""Compare an approved Solana payout list with a proposed one, offline."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
Batch = dict[bytes, tuple[str, int]]


def decode_address(address: str) -> bytes:
    if not 32 <= len(address) <= 44:
        raise ValueError("expected a 32-byte address")
    value = 0
    for char in address:
        digit = BASE58.find(char)
        if digit < 0:
            raise ValueError("invalid Base58 character")
        value = value * 58 + digit
    zeros = len(address) - len(address.lstrip("1"))
    size = zeros + (value.bit_length() + 7) // 8
    if size != 32:
        raise ValueError(f"address decodes to {size} bytes, expected 32")
    return value.to_bytes(32, "big")


def read_batch(path: Path) -> Batch:
    rows: Batch = {}
    with path.open(encoding="ascii", errors="surrogateescape") as source:
        if source.readline().removesuffix("\n") != "address,lamports":
            raise ValueError(f"{path}:1: expected address,lamports")
        for number, line in enumerate(source, 2):
            where = f"{path}:{number}"
            address, comma, amount = line.removesuffix("\n").partition(",")
            if not comma or "," in amount:
                raise ValueError(f"{where}: expected two fields")
            try:
                key = decode_address(address)
            except ValueError as error:
                raise ValueError(f"{where}: {error}") from error
            if key in rows:
                raise ValueError(f"{where}: duplicate recipient {address}")
            if not re.fullmatch(r"0|[1-9][0-9]{0,19}", amount) or int(amount) >= 2**64:
                raise ValueError(f"{where}: expected unsigned 64-bit decimal lamports")
            rows[key] = address, int(amount)
    if not rows:
        raise ValueError(f"{path}: no payments")
    return rows


def differences(approved: Batch, proposed: Batch) -> list[str]:
    changes = []
    for key in sorted(approved.keys() | proposed.keys()):
        if key not in proposed:
            address, amount = approved[key]
            changes.append(f"missing {address}: {amount} lamports")
        elif key not in approved:
            address, amount = proposed[key]
            changes.append(f"extra {address}: {amount} lamports")
        else:
            address, old = approved[key]
            _, new = proposed[key]
            if old != new:
                changes.append(f"changed {address}: {old} -> {new} lamports")
    return changes


def antt_matches(antt: str, approved: Batch, proposed: Batch) -> bool:
    def payments(rows: Batch) -> str:
        entries = (
            f"([ {', '.join(map(str, key))} ], {amount})" for key, (_, amount) in rows.items()
        )
        return "[ " + ", ".join(entries) + " ]"

    here = Path(__file__).resolve().parent
    project = {
        "name": "Review",
        "src": ".",
        "mounts": {"Fang32": str(here), "std": str(here / "../../antt/lib")},
        "native-extensions": ["nat"],
    }
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "antt-project.json").write_text(json.dumps(project), encoding="utf-8")
        source = root / "Lib.antt"
        source.write_text(
            "from Fang32 use matches\n"
            "from std.Bool use Bool, true, false\n"
            "from std.List use [], ◌∷◌\n\n"
            "verdict : Bool\n"
            f"verdict = matches {payments(approved)} {payments(proposed)}\n",
            encoding="utf-8",
        )
        result = subprocess.run(
            [antt, "nf", "--no-cache", source, "verdict"],
            capture_output=True,
            text=True,
            check=False,
        )
    answer = result.stdout.strip()
    if result.returncode or answer not in ("true", "false"):
        raise ValueError(f"AnTT did not return a verdict: {result.stderr.strip()}")
    return answer == "true"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("approved", type=Path)
    parser.add_argument("proposed", type=Path)
    parser.add_argument("--antt", metavar="PATH", help="also run the AnTT comparison")
    args = parser.parse_args()
    try:
        approved = read_batch(args.approved)
        proposed = read_batch(args.proposed)
        changes = differences(approved, proposed)
        if args.antt is not None and antt_matches(args.antt, approved, proposed) != (not changes):
            raise ValueError("AnTT and the file comparison disagree")
    except (OSError, ValueError) as error:
        print(f"fang32: {error}", file=sys.stderr)
        return 2
    if changes:
        print(*changes, sep="\n")
        return 1
    total = sum(amount for _, amount in approved.values())
    print(f"match: {len(approved)} recipients, {total} lamports")
    return 0


if __name__ == "__main__":
    sys.exit(main())
