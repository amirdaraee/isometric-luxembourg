// The events' calendar (layer 13): on which days an event is on, from a rule, so the map shows the right event in
// any year without a list of dates to keep up. The rules are v1's (web/src/calendar.ts on the main branch, from
// research/05-events), for the events drawn in v2. A day is a calendar day in Luxembourg, held as the count of
// days since 1 January 1970.

export type Day = number;
export type Rule = (year: number) => [Day, Day];

export function day(y: number, m: number, d: number): Day { return Math.round(Date.UTC(y, m - 1, d) / 864e5); }
/** 0 Sunday to 6 Saturday. */
export function weekday(d: Day): number { return (((d + 4) % 7) + 7) % 7; }
export function ymd(d: Day): { y: number; m: number; d: number } {
  const t = new Date(d * 864e5);
  return { y: t.getUTCFullYear(), m: t.getUTCMonth() + 1, d: t.getUTCDate() };
}

/** Easter Sunday (Gregorian), by the anonymous Gregorian algorithm. */
export function easter(year: number): Day {
  const a = year % 19, b = Math.floor(year / 100), c = year % 100, d = Math.floor(b / 4), e = b % 4;
  const f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3);
  const h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4;
  const l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451);
  return day(year, Math.floor((h + l - 7 * m + 114) / 31), ((h + l - 7 * m + 114) % 31) + 1);
}

export const RULES: Record<string, Rule> = {
  // Winterlights: the Friday nine days before the first Sunday of Advent, to the first Sunday of January
  winterlights: (y) => {
    const xmas = day(y, 12, 25);
    const advent1 = xmas - ((weekday(xmas) || 7) + 21);
    const jan1 = day(y + 1, 1, 1);
    return [advent1 - 9, jan1 + ((7 - weekday(jan1)) % 7)];
  },
  // the Octave: from the Saturday before the third Sunday after Easter to the fifth Sunday after Easter
  octave: (y) => [easter(y) + 20, easter(y) + 35],
  // Easter Monday
  emaischen: (y) => [easter(y) + 1, easter(y) + 1],
  // Fête de la Musique: the city's weekend (Friday to Sunday) whose Sunday is on or before 15 June
  musicStages: (y) => {
    const j15 = day(y, 6, 15), sun = j15 - weekday(j15);
    return [sun - 2, sun];
  },
  // Blues'n Jazz Rallye: the third Saturday of July
  bluesJazz: (y) => {
    const j1 = day(y, 7, 1), sat = j1 + ((6 - weekday(j1) + 7) % 7) + 14;
    return [sat, sat];
  },
  // the Winterkids' village: from 19 December to the end of Winterlights
  winterkidsVillage: (y) => [day(y, 12, 19), RULES.winterlights(y)[1]],
  // National Day's eve: 22 June (the torchlight procession, the fireworks)
  nationalEve: (y) => [day(y, 6, 22), day(y, 6, 22)],
  // the Schueberfouer's last evening: the fair opens on the Friday between 20 and 26 August and runs twenty days
  schueberfouerClose: (y) => {
    const a20 = day(y, 8, 20), open = a20 + ((5 - weekday(a20) + 7) % 7);
    return [open + 19, open + 19];
  },
  // Halloween: from the Saturday of the week before to 31 October
  halloween: (y) => {
    const o31 = day(y, 10, 31);
    return [o31 - 7 - ((weekday(o31) + 1) % 7), o31];
  },
};

/** Is the rule's event on that day? Looks at this year's and last year's (an event over New Year). */
export function ruleOn(rule: string, d: Day): boolean {
  const r = RULES[rule];
  if (!r) return false;
  const y = ymd(d).y;
  return [y - 1, y].some((yy) => { const [a, b] = r(yy); return d >= a && d <= b; });
}

/** The rule's next first day on or after a day (the picker goes there). */
export function nextStart(rule: string, d: Day): Day | null {
  const r = RULES[rule];
  if (!r) return null;
  const y = ymd(d).y;
  for (const yy of [y - 1, y, y + 1]) { const [a, b] = r(yy); if (b >= d) return Math.max(a, d); }
  return null;
}
