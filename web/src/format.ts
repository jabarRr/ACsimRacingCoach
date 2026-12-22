export function lapTime(seconds: number) {
  const thousandths = Math.round(seconds * 1000);
  const rest = ((thousandths % 60000) / 1000).toFixed(3).padStart(6, "0");
  return `${Math.floor(thousandths / 60000)}:${rest}`;
}

export function gapText(seconds: number, digits = 2) {
  const text = Math.abs(seconds).toFixed(digits);
  return Number(text) === 0 ? text : `${seconds > 0 ? "+" : "−"}${text}`;
}

export const metres = (value: number | null) =>
  value === null ? "–" : `${Math.round(value).toLocaleString("en")} m`;

// The game's names look like "ks_vallelunga".
export const gameName = (name: string) => name.replace(/^ks_/, "").replaceAll("_", " ");

export const capitalise = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
