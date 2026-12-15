/**
 * Date and number formatting for the page. Everything goes through Intl, and this is
 * the only file that decides how dates and numbers look (.claude/rules/frontend.md).
 *
 * Timestamps in the data are UTC. They are shown in the visitor's own time zone (SPEC W1).
 * Draw dates have no time of day, so they are formatted in UTC. Otherwise a visitor west
 * of Greenwich would see every draw a day early.
 */

/** Canadian English, to match the page's language and its audience. */
const LOCALE = "en-CA";

/** Full date and time with the time zone, e.g. "December 7, 2026 at 9:34 a.m. PST". */
const DATE_TIME = new Intl.DateTimeFormat(LOCALE, {
  year: "numeric",
  month: "long",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
  timeZoneName: "short",
});

/** Short date in the visitor's time zone, for news items. */
const DATE = new Intl.DateTimeFormat(LOCALE, { year: "numeric", month: "short", day: "numeric" });

/** Short date kept in UTC, for calendar dates such as a draw's date. */
const CALENDAR_DATE = new Intl.DateTimeFormat(LOCALE, {
  year: "numeric",
  month: "short",
  day: "numeric",
  timeZone: "UTC",
});

/** Month and year kept in UTC, for chart axes, e.g. "Jan 2025". */
const MONTH_YEAR = new Intl.DateTimeFormat(LOCALE, {
  year: "numeric",
  month: "short",
  timeZone: "UTC",
});

/** Year alone, kept in UTC, for chart axes, e.g. "2025". */
const YEAR = new Intl.DateTimeFormat(LOCALE, { year: "numeric", timeZone: "UTC" });

/** Whole numbers with thousands separators, e.g. "6,000". */
const NUMBER = new Intl.NumberFormat(LOCALE);

/** Short numbers for chart axes, e.g. "50K". */
const COMPACT = new Intl.NumberFormat(LOCALE, { notation: "compact", maximumFractionDigits: 1 });

/** Numbers with at most one decimal, e.g. "5" or "4.5". */
const DECIMAL = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 1 });

/** Whole percentages, e.g. "60%". */
const PERCENT = new Intl.NumberFormat(LOCALE, { style: "percent", maximumFractionDigits: 0 });

/** A timestamp exactly as the pipeline writes it, e.g. 2026-12-07T17:34:26Z. */
const TIMESTAMP_PATTERN = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;

/** A calendar date, e.g. 2026-12-07. */
const CALENDAR_DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

/**
 * Parse a timestamp from the data.
 * @param {unknown} value A string such as "2026-12-07T17:34:26Z".
 * @returns {Date | null} The moment it names, or null if it isn't a valid timestamp.
 */
export function parseTimestamp(value) {
  if (typeof value !== "string" || !TIMESTAMP_PATTERN.test(value)) {
    return null;
  }
  return validDate(new Date(value));
}

/**
 * Parse a calendar date from the data as midnight UTC.
 * @param {unknown} value A string such as "2026-12-07".
 * @returns {Date | null} Midnight UTC on that day, or null if it isn't a valid date.
 */
export function parseCalendarDate(value) {
  if (typeof value !== "string" || !CALENDAR_DATE_PATTERN.test(value)) {
    return null;
  }
  return validDate(new Date(`${value}T00:00:00Z`));
}

/**
 * Reject the "Invalid Date" that Date returns for impossible values.
 * @param {Date} date
 * @returns {Date | null} The same date, or null if it is invalid.
 */
function validDate(date) {
  return Number.isNaN(date.getTime()) ? null : date;
}

/**
 * Format a moment as a full local date and time with the time zone.
 * @param {Date} date
 * @returns {string}
 */
export function formatDateTime(date) {
  return DATE_TIME.format(date);
}

/**
 * Format a moment as a short local date.
 * @param {Date} date
 * @returns {string}
 */
export function formatDate(date) {
  return DATE.format(date);
}

/**
 * Format a calendar date from parseCalendarDate, keeping its day in every time zone.
 * @param {Date} date
 * @returns {string}
 */
export function formatCalendarDate(date) {
  return CALENDAR_DATE.format(date);
}

/**
 * Format a time as a month and year in UTC, such as "Jan 2025".
 * @param {Date} date
 * @returns {string}
 */
export function formatMonthYear(date) {
  return MONTH_YEAR.format(date);
}

/**
 * Format a time as a year in UTC, such as "2025".
 * @param {Date} date
 * @returns {string}
 */
export function formatYear(date) {
  return YEAR.format(date);
}

/**
 * Format a whole number with thousands separators.
 * @param {number} value
 * @returns {string}
 */
export function formatNumber(value) {
  return NUMBER.format(value);
}

/**
 * Format a number briefly for a chart axis, such as "50K".
 * @param {number} value
 * @returns {string}
 */
export function formatCompact(value) {
  return COMPACT.format(value);
}

/**
 * Format a number with at most one decimal, such as "4.5".
 * @param {number} value
 * @returns {string}
 */
export function formatDecimal(value) {
  return DECIMAL.format(value);
}

/**
 * Format a ratio as a whole percentage, such as 0.6 as "60%".
 * @param {number} ratio
 * @returns {string}
 */
export function formatPercent(ratio) {
  return PERCENT.format(ratio);
}
