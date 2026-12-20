# Walkthrough outline

A plan for a video of about 8 minutes. The recommendation, the map and the heatmap come first, because the rules and the interface are 80% of the grade. For 5 minutes, leave out the rows marked *cut* and say less in the others.

| Time | Show | Say |
| --- | --- | --- |
| 0:00 | The empty form | A truck can leave in good weather and meet a storm eight hours later. This app compares routes by the weather the truck will meet. |
| 0:20 | The **Denver to Chicago** demo, which has crosswind and a 32,000 lb load | The yellow banner: simulated weather is always labelled. Route A is fastest but has 125 No Travel miles, so Route B wins. Read the reason aloud. |
| 1:20 | Route A's card, then mile 550 in its checkpoint table | Each checkpoint uses the weather at the truck's arrival time. The wind here is Severe, and the load makes it No Travel. |
| 2:10 | Drag the slider, switch to **Wind** and back, press play | The shading follows the slider. The circles show the risk when the truck gets there. Everything is drawn in the browser, so dragging needs no requests. |
| 3:20 | **Edit**, then a load of 30,000 lb | The same miles become Severe. This is the 30,000 lb load rule. Route B still wins. |
| 4:05 | The **Chicago to Atlanta** demo with the closed scenario (*cut*) | Every route has No Travel miles, so none is recommended. The app shows the least bad one, Route C, with a warning. It has the lowest average risk. |
| 4:35 | A short live trip, such as Philadelphia to Baltimore | Up to three real truck routes from TomTom, and the forecast from Open-Meteo. It takes a few seconds, because TomTom's routes may not be stored. |
| 5:25 | `features/risk/domain.py` and `features/recommendation/domain.py` | The rules are plain Python. The ranking is one list, and the first difference decides. |
| 6:15 | `fixtures/risk-cases.json`, `openapi.json` and one generated hook (*cut*) | Both copies of the risk rules pass the same cases. Orval writes the React hooks from Django's description of the API. |
| 7:15 | The README's "How we read the brief" | No Travel ranks first, and why. Missing weather is Unknown, never Low. |
| 7:45 | The README's "Known limits" | What you would do next: rest breaks, and a shared limit for TomTom. |

Click the logo to return to the empty form between trips.

## Check before recording

- Open the app a minute before, because the first visit after a quiet spell is slower.
- Run the live trip once first. Its weather, and so the recommendation, can change.
- Each live trip uses one to three requests of TomTom's monthly quota. Show other scenarios on the demos, which use none.
- Plan fewer than 10 trips a minute, or the app refuses for a moment.
- Do not promise that a heavier load changes the recommended route in the crosswind demo. It changes only the levels.
