# Walkthrough outline

A plan for a video of about 8 minutes. Open the app a minute before recording, because the first visit after a quiet spell is slower.

| Time | Show | Say |
| --- | --- | --- |
| 0:00 | The empty form | What the app does: compares truck routes by the weather the truck will meet, not the weather now. |
| 0:30 | A live trip, such as Chicago to Denver | Up to three real truck routes from TomTom, with a 65 mph cap. The forecast comes from Open-Meteo at each arrival time. |
| 1:30 | The recommendation, the cards and the checkpoint table | Read the reason aloud. Point out local times and the assumptions under the cards. |
| 2:15 | **Edit**, then choose the crosswind scenario for the same trip | The yellow banner: simulated weather is always labelled and never starts by itself. |
| 2:45 | The Denver to Chicago demo at 32,000 lb | Route A is fastest but has No Travel miles, so a longer route wins. |
| 3:30 | The same demo at 30,000 lb | Those miles become Severe. This is the 30,000 lb load rule. The recommendation stays the same, because Severe also ranks above time. |
| 4:15 | Drag the slider, press play, switch to Wind | The trucks move with the storm. Everything is drawn in the browser, so dragging needs no requests. |
| 5:00 | The closed scenario | Every route has No Travel miles, so nothing is recommended. The app shows the least bad route with a warning. |
| 5:30 | `features/risk/domain.py`, `features/recommendation/domain.py` and `fixtures/risk-cases.json` | The rules are plain Python with tests. The browser's copy must pass the same cases. |
| 6:30 | `openapi.json` and one generated hook | Django describes the API, and Orval writes the React hooks, so the two sides cannot drift apart. |
| 7:00 | The README's "How we read the brief" | No Travel ranks first, and why. Missing weather is Unknown, never Low. |
| 7:40 | The README's "Known limits" | What you would do next: rest breaks, and a shared limit for TomTom. |

## Check before recording

- Heavy loads change the levels in the crosswind demo, but not which route is recommended. Do not promise that they will.
- Live weather may be calm. That is normal, and it is why the scenarios exist.
- Live trips use TomTom's monthly quota: one to three requests each.
