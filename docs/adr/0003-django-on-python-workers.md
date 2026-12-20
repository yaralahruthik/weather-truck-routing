# Run Django on Cloudflare Python Workers, and draw the heatmap in the browser

One Python Worker serves both the web app and the Django API. We chose it over Cloudflare Containers because there is one thing to deploy, one origin and no image to maintain. A trial deployment showed that Django, Ninja and Pydantic run there, but a Worker has 128 MB of memory, no threads, and runs Python several times slower than a laptop.

Interpolating 49 hourly frames over a grid took the trial Worker past its memory limit. So the API sends hourly values at no more than 120 places, and the browser turns them into the heatmap. This also keeps the slider smooth, because moving it needs no request.

## Consequences

- `apps/api/src/entry.py` is the only file that knows about Cloudflare. Moving to a container means replacing that file, the cache and the rate limiter.
- All request handling is async, and nothing may start a thread.
- `httpx` is pinned to 0.28.1, the only version that Pyodide patches to work on Workers.
- Deploying needs `pywrangler`, because the `cf` CLI does not set up Python Workers yet.
- Code that runs per route point or per Checkpoint must stay cheap. The API schemas use plain Pydantic models because Ninja's own `Schema` class made building a plan about 15 times slower.
