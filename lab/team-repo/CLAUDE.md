# stats

A small statistics library. Python 3.12, no dependencies.

- Run the tests with `uv run pytest -q`.
- Never push; a person pushes after reading the diff.

## Public functions

- Every public function in `stats.py` raises `ValueError` with a
  message naming the function when its input list is empty.
- Every new public function gets tests in `tests/test_stats.py`,
  including one for the empty input.
