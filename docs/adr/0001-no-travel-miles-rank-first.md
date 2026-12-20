# No Travel miles rank first

The brief ranks Routes by fewest Severe miles, then High miles, then Average Risk, then travel time, and does not mention No Travel. Read literally, a heavier load could make a dangerous Route rank better, because the load rules turn its Severe miles into No Travel miles. We therefore compare No Travel miles first and then follow the brief's order.

## Consequences

When every Route has No Travel miles, we recommend none of them. One is still shown as the Least-Bad Route, with a warning.

The Least-Bad Route is the one with the lowest Average Risk, then the shortest travel time. The usual order does not work here: its first measure is No Travel miles, so a difference of 0.1 miles, far less than the gap between Checkpoints, could choose a Route with hundreds of Severe miles over one with none. The brief does not cover this case. As a result, the Least-Bad Route may have a few more No Travel miles than another, and the app says so when it does.
