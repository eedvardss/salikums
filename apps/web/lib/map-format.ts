const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})/;

/** "2024-05-01…" as "01.05.2024."; other values become `fallback` (default: unchanged). */
export function formatDate(value: string | undefined, fallback = value ?? "") {
  const match = value && ISO_DATE.exec(value);
  return match ? `${match[3]}.${match[2]}.${match[1]}.` : fallback;
}
