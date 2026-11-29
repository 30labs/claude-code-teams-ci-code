# One Setup, Whole Team: code

The code for the book *One Setup, Whole Team*.

- `lab/`: every file a chapter builds, the scripts that ran each setup, and their tests. Start
  with `lab/README.md`.
- `sessions/`: the recorded output of the runs the chapters quote.
- `SOURCES.md`: where each fact in the book was read from, with the versions it was checked at.

Run the tests from `lab/` with `uv run pytest -q`.

A few tests also check the book's own text, which is not in this repository: 14 of them fail
without the chapters, and the other 306 pass.
