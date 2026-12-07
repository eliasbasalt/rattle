# Fang32

Compare a proposed Solana payout file with an independently saved approval
before signing. Both files in `testdata/` total 10 lamports. A wallet showing
only the first and last eight characters would display the same recipients,
but one character in the middle of an address changes 15 of its 32 bytes.

Run from this directory with Python 3.9 or newer (`python` on Windows):

```sh
python3 fang32.py testdata/approved.csv testdata/lookalike.csv
python3 -m unittest -v
```

The first command prints the full missing and extra addresses and exits 1.
For a changed amount it prints the old and new lamports. Exit 0 means the
lists match in any order. Exit 2 means invalid input or a failed check.

Each file starts with `address,lamports` and lists at least one payment.
Write one unquoted pair per line, with no spaces or blank lines. Each address
must occur once and decode from Base58 to exactly 32 bytes. The 43-character
test address does. Adding a leading `1` makes it 44 characters but 33 bytes.
Use decimal lamports from 0 through 18446744073709551615, without leading zeros.

## Run the AnTT comparison

The default command uses only Python. To check the proof, keep this directory
at `rattle/examples/fang32` in a full checkout and put
[AnTT](https://github.com/anthropics/rattle/tree/main/antt#getting-started)
on `PATH`. From here, run:

```sh
antt check --no-cache src
python3 fang32.py --antt antt testdata/approved.csv testdata/lookalike.csv
FANG32_ANTT=antt python3 -m unittest -v
```

`--antt` also evaluates `matches` on the decoded lists. It looks up and
removes one matching pair at a time, so this mode is best for small examples.
A checker error or disagreement with Python stops the comparison with exit 2.

[`matches_iff`](src/Lib.antt) states that `matches` returns true exactly when
both lists are valid and one is a permutation of the other's full
`(address bytes, lamports)` pairs. A valid list is nonempty, has no repeated
address, and contains only 32-byte addresses and unsigned 64-bit amounts.
The proof covers this AnTT function, not Python's parsing, Base58 decoding,
input conversion or diagnostics.

This research example checks files only. It cannot verify ownership or the
transaction a wallet will sign. It never contacts a chain or sends funds.
