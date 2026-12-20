# Never cache or store TomTom results

TomTom's terms (section 11.4, updated 1 December 2026) prohibit caching or storing results, except in clients as the response's control headers allow, and prohibit caching to serve several users. We pass routes through to the browser and keep none of them on the server, even though caching would save quota and make shared Trip links load faster.

## Consequences

- Reloading a Trip link requests its Routes again.
- Recorded TomTom responses never go in the repository. Tests use hand-written responses, and Demo Routes come from public-domain road data.
- Weather and address lookups come from other providers and may be cached.
