"""Reports published by other teams, fetched over HTTPS."""

import httpx

from reports.types import Samples

TIMEOUT = 10.0
"""Seconds to wait for a published report before giving up."""


def fetch_samples(url: str) -> Samples:
    """Return the samples of a published report."""
    if not url.startswith("https://"):
        raise ValueError(f"not an https URL: {url}")
    response = httpx.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    return [float(line) for line in response.text.split()]
