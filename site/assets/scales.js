/**
 * Scale and axis maths for the charts in charts.js: mapping values to pixels, choosing
 * round axis ticks, and choosing date ticks that fit the chart's width.
 *
 * These are pure functions, tested in tests/js/scales.test.mjs.
 */

/** Tick steps are 1, 2 or 5 times a power of ten, which read as round numbers. */
const NICE_STEPS = [1, 2, 5, 10];

/** Multiplying a nice step by this moves niceStep() on to the next nice step. */
const NEXT_STEP = 1 + 1e-9;

/** Ticks are rounded to this many significant digits, to drop floating-point noise. */
const TICK_PRECISION = 12;

/** Date ticks fall every this many months: the first spacing that fits is used. */
const MONTH_STEPS = [1, 2, 3, 6, 12, 24, 36, 60, 120];

/** Months in a year. */
const MONTHS_PER_YEAR = 12;

/**
 * Build a function that maps a value in one range to another, in a straight line.
 * @param {number} domainMin The value that maps to rangeMin.
 * @param {number} domainMax The value that maps to rangeMax.
 * @param {number} rangeMin
 * @param {number} rangeMax
 * @returns {(value: number) => number} Maps any value; a zero-width domain maps to the
 *   middle of the range.
 */
export function linearScale(domainMin, domainMax, rangeMin, rangeMax) {
  const span = domainMax - domainMin;
  if (span === 0) {
    return () => (rangeMin + rangeMax) / 2;
  }
  return (value) => rangeMin + ((value - domainMin) / span) * (rangeMax - rangeMin);
}

/**
 * Choose round tick values that cover a range, such as 500, 510, 520 for 507 to 523.
 * @param {number} min The smallest value to cover.
 * @param {number} max The largest value to cover.
 * @param {number} maxTicks At most this many ticks, and at least 2.
 * @returns {number[]} Ascending. The first is at or below min, the last at or above max.
 */
export function niceTicks(min, max, maxTicks) {
  const low = Math.min(min, max);
  const high = min === max ? low + 1 : Math.max(min, max);
  const intervals = Math.max(1, Math.floor(maxTicks) - 1);
  let step = niceStep((high - low) / intervals);
  // Rounding outwards can add an interval, so widen the step until the ticks fit.
  while (Math.ceil(high / step) - Math.floor(low / step) > intervals) {
    step = niceStep(step * NEXT_STEP);
  }
  const first = Math.floor(low / step);
  const last = Math.ceil(high / step);
  const ticks = [];
  for (let i = first; i <= last; i += 1) {
    ticks.push(Number((i * step).toPrecision(TICK_PRECISION)));
  }
  return ticks;
}

/**
 * Round a step up to the next 1, 2 or 5 times a power of ten.
 * @param {number} raw A positive step.
 * @returns {number}
 */
function niceStep(raw) {
  const power = 10 ** Math.floor(Math.log10(raw));
  const fraction = raw / power;
  const nice = NICE_STEPS.find((step) => fraction <= step) ?? NICE_STEPS[NICE_STEPS.length - 1];
  return nice * power;
}

/**
 * Choose date ticks on month boundaries between two times, as few months apart as fit.
 * @param {number} start The first time in milliseconds.
 * @param {number} end The last time in milliseconds.
 * @param {number} maxTicks At most this many ticks.
 * @returns {{time: number, yearly: boolean}[]} Midnight UTC on the first of a month.
 *   `yearly` says the ticks are a year or more apart, so a year alone labels them.
 */
export function dateTicks(start, end, maxTicks) {
  const firstMonth = monthIndex(start) + (isMonthStart(start) ? 0 : 1);
  const lastMonth = monthIndex(end);
  for (const step of MONTH_STEPS) {
    const months = [];
    for (let m = Math.ceil(firstMonth / step) * step; m <= lastMonth; m += step) {
      months.push(m);
    }
    if (months.length <= maxTicks) {
      const yearly = step >= MONTHS_PER_YEAR;
      return months.map((m) => ({ time: monthStart(m), yearly }));
    }
  }
  return [];
}

/**
 * Number a time's month from year 0, so months can be counted across years.
 * @param {number} time Milliseconds.
 * @returns {number}
 */
function monthIndex(time) {
  const date = new Date(time);
  return date.getUTCFullYear() * MONTHS_PER_YEAR + date.getUTCMonth();
}

/**
 * Check whether a time is midnight UTC on the first of a month.
 * @param {number} time Milliseconds.
 * @returns {boolean}
 */
function isMonthStart(time) {
  return monthStart(monthIndex(time)) === time;
}

/**
 * Return midnight UTC on the first day of a month numbered by monthIndex().
 * @param {number} index
 * @returns {number} Milliseconds.
 */
function monthStart(index) {
  return Date.UTC(Math.floor(index / MONTHS_PER_YEAR), index % MONTHS_PER_YEAR, 1);
}

/**
 * Decide how many labels to skip so labels of a given width don't overlap.
 * @param {number} slotWidth The space each item gets along the axis, in pixels.
 * @param {number} labelWidth The width one label needs, gap included, in pixels.
 * @returns {number} 1 to label every item, 2 for every other one, and so on.
 */
export function labelStep(slotWidth, labelWidth) {
  return Math.max(1, Math.ceil(labelWidth / Math.max(slotWidth, 1)));
}
