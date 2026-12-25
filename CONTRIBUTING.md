# Contributing

Thanks for helping Indonesian SMEs become easier for AI answer engines to
understand — honestly.

- Keep the tool offline-first and dependency-free at runtime.
- Never add scraping that ignores `robots.txt` or site terms, fake reviews,
  citation buying, or ranking guarantees.
- New checks must show their evidence and score transparently.
- Add or update tests for every behavior change; the full suite must pass
  offline with no API keys:

  ```bash
  PYTHONPATH=src python3 -m unittest discover -s tests -v
  ```

- Example data must be synthetic or published with the business owner's
  written consent. No secrets, customer data, or private documents in issues,
  fixtures, or pull requests.
