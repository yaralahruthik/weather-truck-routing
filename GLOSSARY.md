# Weather-Aware Truck Routing

Helps a truck driver choose between routes for one trip by comparing the weather the truck would meet on each route and the time each route takes.

## Language

### Trip and routes

**Trip**:
One planned drive from an origin to a destination, with a **Departure Time** and a **Load Weight**.
_Avoid_: Journey, shipment, job

**Departure Time**:
The date and time at which the truck leaves the origin of a **Trip**.
_Avoid_: Start time

**Route**:
One distinct road path from the origin to the destination of a **Trip**. A near-duplicate of another path is not a separate **Route**.
_Avoid_: Option, alternative, path

**Checkpoint**:
A point on a **Route** at which weather is assessed for the truck's **ETA** there. The origin and the destination are always **Checkpoints**.
_Avoid_: Waypoint, stop, sample

**Checkpoint Spacing**:
The distance along a **Route** between consecutive **Checkpoints**: 10, 25 or 50 miles. The last gap may be shorter, because the destination is always a **Checkpoint**.
_Avoid_: Interval, sampling rate

**Checkpoint Miles**:
The miles of a **Route** that take a **Checkpoint's** **Risk Level**: the road halfway to the neighbouring **Checkpoint** on each side.
_Avoid_: Segment, leg

**Corridor**:
The area within about 25 miles of any **Route** of a **Trip**.
_Avoid_: Buffer, region

**ETA**:
The time at which the truck is expected to reach a point on a **Route**, assuming continuous driving from the **Departure Time** with no rest breaks.
_Avoid_: Arrival time

### Weight

**Load Weight**:
The weight of the cargo alone, in pounds. The load rules for wind use this weight.
_Avoid_: Weight, truck weight, payload

**Gross Weight**:
The total weight of the truck: its empty weight plus the **Load Weight**.
_Avoid_: Total load, truck weight

### Weather and risk

**Wind**:
The sustained wind speed, in miles per hour. It contributes to the **Risk Level**.
_Avoid_: Gust, wind gust

**Gust**:
A brief peak in wind speed above the **Wind**. It is shown to the driver but does not affect the **Risk Level**.
_Avoid_: Wind, wind speed

**Risk Level**:
The danger that weather poses to the truck at a **Checkpoint**, set by the worst of **Wind**, rain and snow after the load rules apply. From least to most dangerous: **Low**, **Moderate**, **High**, **Severe**, **No Travel**.
_Avoid_: Risk score, severity, danger level

**Low**:
The least dangerous **Risk Level**, worth 0 in the **Average Risk**.
_Avoid_: Safe, clear

**Moderate**:
The **Risk Level** above **Low**, worth 1 in the **Average Risk**.
_Avoid_: Medium

**High**:
The **Risk Level** above **Moderate**, worth 2 in the **Average Risk**.
_Avoid_: Elevated

**Severe**:
The **Risk Level** above **High**, worth 3 in the **Average Risk**. It is the most dangerous level at which the truck may still travel.
_Avoid_: Extreme, critical

**No Travel**:
The most dangerous **Risk Level**, worth 4 in the **Average Risk**, at which the truck should not drive.
_Avoid_: Closed, blocked, impassable

**Unknown**:
The state of a **Checkpoint** whose weather is unavailable. It is not a **Risk Level**.
_Avoid_: Low, no risk, missing

**Average Risk**:
The mean value of the **Risk Levels** along a **Route**, weighted by miles rather than by **Checkpoints**.
_Avoid_: Risk score, overall risk

**Forecast Hour**:
A whole number of hours after the **Departure Time**, from 0 to 48.
_Avoid_: Hours from now, time offset

### Recommendation

**Recommended Route**:
The best-ranked **Route** of a **Trip** that has no **No Travel** miles. A **Trip** has none when every **Route** has **No Travel** miles or while any **Checkpoint** is **Unknown**.
_Avoid_: Best route, safest route, fastest route

**Least-Bad Route**:
The **Route** with the lowest **Average Risk** in a **Trip** whose **Routes** all have **No Travel** miles. The faster one wins if they are equal. It is shown with a warning and is never a **Recommended Route**.
_Avoid_: Fallback route, recommended route

### Simulation

**Simulated Weather**:
Invented, repeatable weather that stands in for a forecast when the driver asks for it. It is always labelled and is never a forecast.
_Avoid_: Fake forecast, test weather, mock weather

**Scenario**:
A named pattern of **Simulated Weather**, timed from the **Departure Time**: calm, crosswind, heavy snow or closed.
_Avoid_: Preset, mode

**Demo Route**:
An illustrative **Route** prepared in advance for a demo **Trip**. It is not suitable for navigation and is only used with **Simulated Weather**.
_Avoid_: Sample route, fake route
