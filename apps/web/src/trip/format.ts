const miles = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

export const formatMiles = (value: number): string =>
  `${value > 0 && value < 1 ? "<1" : miles.format(value)} mi`;

export const formatPounds = (value: number): string => `${miles.format(value)} lb`;

export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${rest} min`;
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}

/** The clock a driver would see at that place, with the zone named. */
export function formatLocalTime(time: string | number, timeZone: string): string {
  return new Intl.DateTimeFormat("en-US", {
    timeZone,
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(new Date(time));
}

export const formatWind = (mph: number): string => `${Math.round(mph)} mph`;

/** Two decimals, because the first rain limit is 0.10 in/hr. */
export const formatRate = (rate: number): string => `${rate.toFixed(2)} in/hr`;
