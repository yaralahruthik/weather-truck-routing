import { RISK_COLOURS, UNKNOWN_COLOUR } from "@/features/risk/colours";
import {
  CONDITION_NAMES,
  LEVEL_NAMES,
  LEVEL_SYMBOLS,
  UNKNOWN_SYMBOL,
} from "@/features/risk/labels";
import { formatRate, formatWind } from "@/features/risk/readings";
import { RiskLevel } from "@/features/risk/risk";
import type { Checkpoint } from "@/features/trip-plan/trip-plan";
import { formatLocalTime, formatMiles } from "@/shared/format";

/** Built with text nodes, because MapLibre popups live outside React. */
export function checkpointPopup(checkpoint: Checkpoint, simulated: boolean): HTMLElement {
  const { level, weather, causes } = checkpoint;
  const root = element("div", "flex w-56 flex-col gap-1.5 text-[0.8125rem] text-foreground");

  const heading = element("div", "flex items-center gap-2 text-sm font-semibold");
  const badge = element(
    "span",
    "grid size-5 place-items-center rounded-full text-[0.6875rem] font-bold",
    level === null ? UNKNOWN_SYMBOL : LEVEL_SYMBOLS[level],
  );
  badge.style.backgroundColor = level === null ? UNKNOWN_COLOUR : RISK_COLOURS[level];
  badge.style.color = level === null || level >= 3 ? "#ffffff" : "#14212b";
  badge.ariaHidden = "true";
  heading.append(badge, describeLevel(level));
  root.append(heading);

  if (causes.length > 0) {
    const names = causes.map((cause) => CONDITION_NAMES[cause].toLowerCase()).join(" and ");
    root.append(
      element(
        "p",
        "text-muted-foreground",
        `Because of ${names}${checkpoint.loadRuleApplied ? ", raised one level by the load" : ""}`,
      ),
    );
  }

  const details = element("dl", "grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 tabular-nums");
  const row = (name: string, value: string) =>
    details.append(element("dt", "text-muted-foreground", name), element("dd", "", value));
  row("ETA", formatLocalTime(checkpoint.eta, checkpoint.timeZone));
  row("Distance", `${formatMiles(checkpoint.milesFromStart)} from start`);
  if (weather) {
    const gust = weather.gustMph === null ? "" : `, gusts ${formatWind(weather.gustMph)}`;
    row("Wind", `${formatWind(weather.windMph)}${gust}`);
    row("Rain", formatRate("rain", weather.rainInPerHr));
    row("Snow", formatRate("snow", weather.snowInPerHr));
  }
  root.append(details);

  if (!weather) {
    root.append(element("p", "text-muted-foreground", "No weather was available here."));
  } else if (simulated) {
    root.append(element("p", "font-medium", "Simulated weather, not a forecast"));
  }
  return root;
}

function describeLevel(level: Checkpoint["level"]): string {
  if (level === null) return "Unknown risk";
  return level === RiskLevel.NoTravel ? LEVEL_NAMES[level] : `${LEVEL_NAMES[level]} risk`;
}

function element(tag: string, className: string, text?: string): HTMLElement {
  const node = document.createElement(tag);
  node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
