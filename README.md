# GEO Audit Engine for Indonesian SMEs

An evidence-first, offline-capable CLI that audits how clearly a small
business's **public** information can be understood and cited by AI answer
engines (Generative Engine Optimization, GEO). It generates 20 deterministic
buyer questions in Indonesian and English, checks entity/service/FAQ/schema
completeness from a saved homepage copy, scores gaps transparently out of 100,
collects optional web-search evidence with source URLs, and drafts an
`llms.txt` for human review.

> **Honest scope:** this tool checks observable public-information
> completeness only. It does **not** guarantee AI citations, rankings,
> traffic, or sales. Every fact must be verified by a human before publishing.
> Respect `robots.txt` and site terms; audit only businesses you own or are
> authorized to assess, using public data only.

**Ringkasan Bahasa Indonesia:** alat audit GEO gratis dan terbuka untuk UMKM
Indonesia. Masukkan profil bisnis publik (JSON) dan salinan halaman utama,
lalu alat ini membuat 20 pertanyaan pembeli (Indonesia + Inggris), menilai
kelengkapan nama bisnis, layanan, lokasi, FAQ, schema, robots.txt, dan
llms.txt dengan bukti tertulis, serta menyusun draf llms.txt. Tanpa janji
ranking atau penjualan; semua fakta wajib dicek manusia sebelum diterbitkan.

## Quick start (offline demo, no API key, no network)

```bash
git clone https://github.com/MasIndra1986/geo-audit-engine-id.git
cd geo-audit-engine-id
PYTHONPATH=src python3 -m geo_audit audit \
  --profile examples/business-profile.json \
  --html examples/site-fixture.html \
  --robots examples/robots.txt \
  --llms examples/llms.txt \
  --provider fixture \
  --out-dir out
```

Output: `out/report.md`, `out/report.json`, and `out/llms.txt` (draft).
The example business ("Kopi Senja Banyuwangi") and its search evidence are
**synthetic fixtures**, clearly labelled, so the demo runs anywhere offline.

Install as a package instead:

```bash
pip install .
geo-audit questions --profile examples/business-profile.json
geo-audit llms --profile examples/business-profile.json
```

Requires Python 3.10+. Zero runtime dependencies.

## What it checks (100 points, all evidence shown)

| Category | Points | Checks |
|---|---|---|
| Entity clarity | 20 | Business name on page, meta description, location, canonical URL |
| Services | 20 | At least 3 declared services; services actually named on the homepage |
| FAQ | 15 | At least 3 complete FAQ pairs; visible FAQ section or FAQPage schema |
| Schema | 20 | Organization/LocalBusiness, WebSite, Service/Product/FAQPage JSON-LD |
| AI readiness | 15 | `llms.txt` present; `robots.txt` does not block the whole site for AI/search agents |
| Evidence links | 10 | `sameAs` official profiles; a public contact channel |

Each finding reports PASS/WARN/FAIL, the exact evidence observed, and a
concrete recommendation. Missing inputs (for example, no saved HTML) score as
"not checked" warnings rather than silent passes.

## Buyer questions

`generate_questions` deterministically builds 10 Indonesian + 10 English
buyer questions from the profile's services, location, audience, and name —
for example *"Apa kopi seduh manual terbaik di Banyuwangi, Jawa Timur?"* and
*"How much does kopi seduh manual cost at Kopi Senja Banyuwangi?"*. The same
profile always yields the same 20 questions, so audits are comparable over
time and across businesses.

## Search evidence providers

- `--provider fixture` (default): deterministic synthetic results, offline,
  labelled `[fixture]`. For demos and tests only — never present fixture
  output as live evidence.
- `--provider exa`: optional [Exa Search API](https://exa.ai) adapter for
  live evidence with source URLs and dates. It runs **only** when you select
  it and set your own key in the environment:

  ```bash
  EXA_API_KEY=... geo-audit audit --profile my-business.json --provider exa --evidence-queries 4
  ```

  No key is bundled, created, or logged by this project. Each query may
  consume your own Exa credits, so evidence collection defaults to 4 buyer
  questions and is hard-capped at 20. Keep paid usage/auto top-up off unless
  you have set your own budget guard.
- `--provider none`: skip evidence collection entirely.

## Profile format

```json
{
  "name": "Your Business Name",
  "website": "https://your-domain.example",
  "location": "City, Province",
  "description": "One or two true sentences about the business.",
  "services": ["service one", "service two", "service three"],
  "audience": "who you serve",
  "languages": ["id", "en"],
  "faq": [{"question": "...", "answer": "..."}],
  "same_as": ["https://official-profile.example/you"],
  "contact_public": {"whatsapp_business": "+62-..."}
}
```

Public data only: the loader rejects profile keys that look like secrets or
private data (`password`, `api_key`, `customer_data`, ID numbers, bank
accounts, and similar).

## Guardrails

- Audit only your own business or a client who authorized the audit.
- Use saved copies of public pages; do not scrape against site terms, and
  treat a `robots.txt` block as the owner's choice to respect, not bypass.
- Schema and FAQ markup must match visible, true facts. Never invent prices,
  hours, reviews, or availability — in reports, `llms.txt`, or markup.
- Never buy citations, fake reviews, or guaranteed-ranking services.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
# or, with the dev extra installed: pytest
```

Tests cover question generation, secret-key rejection, scoring bounds,
robots blocking detection, the fixture provider, the Exa adapter request
shape (mocked, no network, no real key), and an end-to-end offline CLI run.

## Roadmap

- Public Indonesian SME evaluation set (synthetic + consented profiles) with
  repeated-question citation checks and dated evidence.
- Optional Exa-powered evidence mode in a rate-limited public demo with a
  hard budget cap.
- More checks: opening-hours schema, review-profile consistency, image alt
  text, and Indonesian-language FAQ quality.

## Maintainer

Indra Setiawan — Setia Digital, Banyuwangi, Indonesia.
Landing page: https://masindra1986.github.io/

## License

[MIT](LICENSE)
