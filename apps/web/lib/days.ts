/** Calendar labels for day-grouped lists (deadlines, publication and plan dates). */

const weekdays = [
  "svētdiena",
  "pirmdiena",
  "otrdiena",
  "trešdiena",
  "ceturtdiena",
  "piektdiena",
  "sestdiena",
];
const monthsLocative = [
  "janvārī",
  "februārī",
  "martā",
  "aprīlī",
  "maijā",
  "jūnijā",
  "jūlijā",
  "augustā",
  "septembrī",
  "oktobrī",
  "novembrī",
  "decembrī",
];
const monthsNominative = [
  "janvāris",
  "februāris",
  "marts",
  "aprīlis",
  "maijs",
  "jūnijs",
  "jūlijs",
  "augusts",
  "septembris",
  "oktobris",
  "novembris",
  "decembris",
];
const monthsShort = [
  "janv.",
  "febr.",
  "marts",
  "apr.",
  "maijs",
  "jūn.",
  "jūl.",
  "aug.",
  "sept.",
  "okt.",
  "nov.",
  "dec.",
];

const parse = (iso: string) => {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
};
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** Whole days from `today` to `iso` (both YYYY-MM-DD). */
export const daysBetween = (today: string, iso: string) =>
  Math.round((parse(iso).getTime() - parse(today).getTime()) / 86_400_000);

/** "Rīt · pirmdiena, 12. oktobris"; the year only when it is not `today`'s. */
export function dayHeading(iso: string, today?: string) {
  const d = parse(iso);
  const year =
    today && today.slice(0, 4) === iso.slice(0, 4)
      ? ""
      : ` ${d.getUTCFullYear()}`;
  const label = `${weekdays[d.getUTCDay()]}, ${d.getUTCDate()}. ${monthsNominative[d.getUTCMonth()]}${year}`;
  if (!today) return capital(label);
  const left = daysBetween(today, iso);
  if (left === 0) return `Šodien · ${label}`;
  if (left === 1) return `Rīt · ${label}`;
  if (left === -1) return `Vakar · ${label}`;
  return capital(label);
}

/** "12. oktobrī" for running text. */
export const onDay = (iso: string) => {
  const d = parse(iso);
  return `${d.getUTCDate()}. ${monthsLocative[d.getUTCMonth()]}`;
};

/** Axis parts for a one-day chart column. */
export function dayParts(iso: string) {
  const d = parse(iso);
  return {
    weekday: d.getUTCDay(),
    letter: ["Sv", "P", "O", "T", "C", "Pk", "S"][d.getUTCDay()],
    date: d.getUTCDate(),
    month: monthsShort[d.getUTCMonth()],
    weekend: d.getUTCDay() === 0 || d.getUTCDay() === 6,
  };
}

/** `count` consecutive ISO days starting with `start`. */
export function dayRange(start: string, count: number) {
  const first = parse(start).getTime();
  return Array.from({ length: count }, (_, i) =>
    new Date(first + i * 86_400_000).toISOString().slice(0, 10),
  );
}

/** Group items by a day key, keeping the incoming order. */
export function groupByDay<T>(items: T[], key: (item: T) => string | null) {
  const groups: { day: string | null; items: T[] }[] = [];
  for (const item of items) {
    const day = key(item)?.slice(0, 10) || null;
    const last = groups[groups.length - 1];
    if (last && last.day === day) last.items.push(item);
    else groups.push({ day, items: [item] });
  }
  return groups;
}
