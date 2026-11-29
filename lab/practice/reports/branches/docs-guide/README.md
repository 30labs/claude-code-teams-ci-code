# reports

Saved reports, their summaries, and pages of them.

A report is a text file of numbers, one per line, kept under
`saved/`. The service reads it by name, summarises it, and
splits the list of reports into pages for the index.

## Reading a report

`read_report("latency.txt")` returns the values of
`saved/latency.txt`. A name that points outside `saved/` is
refused with `ValueError`, so a name taken from a user cannot
read any other file.

## Summaries

`summarise(values)` returns the count, the mean, the median and
the 95th percentile of a report's values.

## Reports from other teams

`fetch_values(url)` reads a report another team publishes. Only
`https://` URLs are accepted, and each request gives up after
ten seconds.

## Running the tests

    uv run pytest
