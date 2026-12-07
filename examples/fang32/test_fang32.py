import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fang32 import decode_address

HERE = Path(__file__).resolve().parent
APPROVED = HERE / "testdata/approved.csv"
LOOKALIKE = HERE / "testdata/lookalike.csv"
KEY = "rATTLZZ5v8hpLVGccRgMuYvnb8DBzC1GBY3CNkDkHUe"
OTHER = "3qbR1eZRqXUWroWKKYhbDmR3FfqTHfqSU8zZSxtANzYh"


class Fang32(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.proposed = Path(folder.name) / "proposed.csv"

    def compare(self, approved, proposed, status):
        args = [sys.executable, str(HERE / "fang32.py"), str(approved), str(proposed)]
        if "FANG32_ANTT" in os.environ:
            args.extend(["--antt", os.environ["FANG32_ANTT"]])
        result = subprocess.run(args, check=False, capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stderr or result.stdout)
        if status == 2:
            self.assertEqual(result.stdout, "")
            return result.stderr
        self.assertEqual(result.stderr, "")
        return result.stdout

    def write(self, rows):
        self.proposed.write_bytes(("address,lamports\r\n" + rows).encode())

    def test_decoding(self):
        self.assertEqual(len(KEY), 43)
        self.assertEqual(
            decode_address(KEY).hex(),
            "0c9826d59855403a3dc6b9d21478f73d5907c43512c896fb7fefb6996bc05a9b",
        )
        self.assertEqual(decode_address(OTHER), bytes([42]) * 32)
        self.assertEqual(decode_address("1" * 32), bytes(32))
        self.assertEqual(
            decode_address("1thX6LZfHDZZKUs92febYZhYRcXddmzfzF2NvTkPNE"), bytes(range(32))
        )

    def test_reordering(self):
        self.write(f"{OTHER},3\r\n{KEY},7")
        self.assertEqual(
            self.compare(APPROVED, self.proposed, 0), "match: 2 recipients, 10 lamports\n"
        )

    def test_lookalike(self):
        output = self.compare(APPROVED, LOOKALIKE, 1)
        self.assertIn(f"missing {KEY}: 7 lamports", output)
        self.assertIn(f"extra {KEY[:20]}v{KEY[21:]}: 7 lamports", output)

    def test_equal_totals(self):
        self.write(f"{KEY},6\n{OTHER},4\n")
        output = self.compare(APPROVED, self.proposed, 1)
        self.assertIn(f"changed {KEY}: 7 -> 6 lamports", output)
        self.assertIn(f"changed {OTHER}: 3 -> 4 lamports", output)

    def test_missing_and_extra(self):
        self.write(f"{KEY},7")
        self.assertEqual(self.compare(APPROVED, self.proposed, 1), f"missing {OTHER}: 3 lamports\n")
        self.assertEqual(self.compare(self.proposed, APPROVED, 1), f"extra {OTHER}: 3 lamports\n")

    def test_duplicate_on_either_side(self):
        self.write(f"{KEY},7\n{KEY},7")
        for paths in [(APPROVED, self.proposed), (self.proposed, APPROVED)]:
            self.assertIn(f":3: duplicate recipient {KEY}", self.compare(*paths, 2))

    def test_invalid_addresses(self):
        invalid = [
            "1" + KEY,
            "1" * 31,
            "1" * 33,
            "z" * 44,
            KEY[:-1] + "0",
            KEY + " ",
            KEY[:-1] + "é",
        ]
        for address in invalid:
            with self.subTest(address=address):
                self.write(f"{address},7")
                self.assertIn(f"{self.proposed}:2:", self.compare(APPROVED, self.proposed, 2))

    def test_amount_range(self):
        self.write(f"{KEY},0\n{OTHER},{2**64 - 1}")
        self.assertIn(str(2**64 - 1), self.compare(self.proposed, self.proposed, 0))
        for amount in ["", "-1", "1.0", "1e3", "01", "+1", "1_000", str(2**64)]:
            with self.subTest(amount=amount):
                self.write(f"{KEY},{amount}")
                self.assertIn("lamports", self.compare(APPROVED, self.proposed, 2))

    def test_bad_file(self):
        for data in [b"", b"address,lamports\n", b"address,lamports\n\n", b"address,lamports\n,,"]:
            with self.subTest(data=data):
                self.proposed.write_bytes(data)
                self.assertIn(str(self.proposed), self.compare(APPROVED, self.proposed, 2))

    def test_missing_checker_cannot_match(self):
        result = subprocess.run(
            [sys.executable, HERE / "fang32.py", APPROVED, APPROVED, "--antt", self.proposed],
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
