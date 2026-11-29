---
name: changelog-entry
description: Write a changelog entry for a change in this repository. Use when asked to record a change in CHANGES.md.
---

Add the entry to the top of `CHANGES.md`, creating the file if it does not exist.

Write it as one line in exactly this form, with today's date:

`- YYYY-MM-DD [area] Summary. (team-conventions 1.0.0)`

The summary says what changed, in the past tense.

`area` is the top-level directory the change touched, or `root` for files at the top.
Never add any other text to the file.
