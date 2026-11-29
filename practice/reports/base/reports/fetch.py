"""Reports published by other teams, fetched over HTTPS."""

import httpx


def fetch_values(url: str) -> list[float]:
    """Return the values of a published report."""
    if not url.startswith("https://"):
        raise ValueError(f"not an https URL: {url}")
    response = httpx.get(url, timeout=10)
    response.raise_for_status()
    return [float(line) for line in response.text.split()]
