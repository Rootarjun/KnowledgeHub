# Stress testing

Start the API with one Uvicorn worker and use a disposable database. Install the
project requirements, including Locust, before running the load test.

```powershell
$env:PYTHONPATH = 'src;.'
$env:STRESS_ACCOUNTS = 'officer1:password1,officer2:password2'
.\stress\run.ps1 -Users 5 -SpawnRate 1 -Duration 2m
```

Accounts must have claims officer or reviewer access. Use several test accounts
to measure concurrency: each account has a shared limit of 10 AI requests per
minute. Set `STRESS_CLAIM_ID` to an existing claim and `STRESS_QUESTION` to a
question answerable by the indexed documents. The default claim ID is
`CLM-1004`. Run from the repository root. The API host defaults to
`http://127.0.0.1:8000`; override with `-HostUrl`.

The workload covers normal and streaming knowledge queries and preliminary
assessments. Set `STRESS_INCLUDE_REVIEWS=1` to also submit reviews; each such
request creates a pending review record. Streaming responses count as complete
only when a result event arrives. HTTP 429, failed workflows, and incomplete
streams are reported as failures. Responses may hit Redis caches, so use a
varied question set if you need to measure uncached model capacity.

Locust writes timestamped CSV statistics, failures, exceptions, and an HTML
report to `stress/results/`. Compare request count, P95/P99 latency, failures,
and 429s across runs with 1, 5, 10, and 20 users. These files are ignored by Git.
