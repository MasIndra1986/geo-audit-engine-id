"""Web-search evidence providers.

Two providers ship with the tool:

- ``FixtureProvider``: deterministic, offline, clearly labelled synthetic
  results for demos and tests. It never touches the network.
- ``ExaProvider``: optional adapter for the Exa Search API. It only runs when
  the operator explicitly selects it *and* provides ``EXA_API_KEY`` in the
  environment. No key is bundled, created, or logged by this project, and
  each call may consume the operator's own Exa credits, so the CLI defaults
  to the fixture provider and caps evidence queries.
"""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass
from typing import Callable, Protocol


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str = ""
    published_date: str = ""

    def as_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "published_date": self.published_date,
        }


class SearchProvider(Protocol):
    name: str

    def search(self, query: str, num_results: int = 5) -> list[SearchResult]:
        ...


class FixtureProvider:
    """Offline synthetic evidence. Results are labelled as fixture data."""

    name = "fixture"

    def __init__(self, website: str = "https://example.com"):
        self.website = website

    def search(self, query: str, num_results: int = 5) -> list[SearchResult]:
        results = [
            SearchResult(
                title="[fixture] Business homepage (synthetic example)",
                url=self.website,
                snippet=f"Synthetic fixture result for query: {query}",
            ),
            SearchResult(
                title="[fixture] Directory listing (synthetic example)",
                url="https://example.com/directory",
                snippet="Synthetic fixture result; replace with a real provider for live evidence.",
            ),
        ]
        return results[:num_results]


class ExaProvider:
    """Exa Search API adapter (https://exa.ai). Requires EXA_API_KEY env var."""

    name = "exa"
    endpoint = "https://api.exa.ai/search"

    def __init__(
        self,
        api_key: str | None = None,
        opener: Callable | None = None,
        timeout: float = 30.0,
    ):
        self.api_key = api_key if api_key is not None else os.environ.get("EXA_API_KEY", "")
        if not self.api_key:
            raise ValueError(
                "Exa provider selected but EXA_API_KEY is not set in the environment. "
                "Set it yourself or use --provider fixture. This tool never creates keys."
            )
        self._opener = opener or urllib.request.urlopen
        self.timeout = timeout

    def search(self, query: str, num_results: int = 5) -> list[SearchResult]:
        payload = json.dumps(
            {
                "query": query,
                "numResults": max(1, min(num_results, 10)),
                "contents": {"text": {"maxCharacters": 500}},
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "User-Agent": "geo-audit-engine-id/0.1.0",
            },
        )
        with self._opener(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        results: list[SearchResult] = []
        for item in data.get("results", []):
            results.append(
                SearchResult(
                    title=str(item.get("title", "")),
                    url=str(item.get("url", "")),
                    snippet=str(item.get("text", ""))[:500],
                    published_date=str(item.get("publishedDate", "")),
                )
            )
        return results


def get_provider(name: str, website: str = "https://example.com") -> SearchProvider | None:
    if name == "none":
        return None
    if name == "fixture":
        return FixtureProvider(website=website)
    if name == "exa":
        return ExaProvider()
    raise ValueError(f"Unknown provider '{name}'. Choose fixture, exa, or none.")
