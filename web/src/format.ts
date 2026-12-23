export function formatNumber(value: number): string {
  return value.toLocaleString("en-US");
}

export function formatCount(value: number, one: string, many: string): string {
  if (value === 1) {
    return "1 " + one;
  }
  return formatNumber(value) + " " + many;
}

export function formatDuration(milliseconds: number): string {
  const seconds = Math.round(milliseconds / 1000);
  if (seconds < 60) {
    return seconds + " sec";
  }
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) {
    return minutes + " min";
  }
  const hours = Math.floor(minutes / 60);
  return hours + " hr " + (minutes % 60) + " min";
}

export function formatDate(milliseconds: number): string {
  return new Date(milliseconds).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "UTC",
  });
}
