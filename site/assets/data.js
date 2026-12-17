/**
 * Checks for the data files, shared by both pages.
 *
 * Everything in site/data/ comes from outside sources, so it is treated as untrusted:
 * - a record with missing or wrongly typed fields is skipped, not shown half-broken;
 * - a file without the expected top-level shape puts its section in the error state;
 * - a URL becomes a link only if it starts with http:// or https://.
 *
 * These are pure functions, tested in tests/js/data.test.mjs.
 */

/** Only these schemes may become links, which keeps out javascript: and data: URLs. */
const WEB_URL_PATTERN = /^https?:\/\//;

/** A data file that doesn't have the shape the page expects. */
export class DataError extends Error {
  /**
   * @param {string} message What is wrong, for the browser console.
   */
  constructor(message) {
    super(message);
    this.name = "DataError";
  }
}

/**
 * Return a top-level list from a data file.
 * @param {unknown} data The parsed file.
 * @param {string} field The list's key.
 * @param {string} file The file's name, for the error message.
 * @returns {unknown[]}
 * @throws {DataError} If the file has no such list.
 */
export function listField(data, field, file) {
  const list = isRecord(data) ? data[field] : undefined;
  if (!Array.isArray(list)) {
    throw new DataError(`${file} has no "${field}" list`);
  }
  return list;
}

/**
 * Keep the records that pass a check, and log how many were dropped.
 * @param {unknown[]} records
 * @param {(record: unknown) => boolean} isValid
 * @param {string} file The file's name, for the console message.
 * @returns {object[]}
 */
export function keepValid(records, isValid, file) {
  const valid = records.filter(isValid);
  const skipped = records.length - valid.length;
  if (skipped > 0) {
    console.warn(`Skipped ${skipped} malformed record(s) in ${file}`);
  }
  return valid;
}

/**
 * Check for a plain object, as opposed to null, an array, or a primitive.
 * @param {unknown} value
 * @returns {boolean}
 */
export function isRecord(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Check for a non-empty string.
 * @param {unknown} value
 * @returns {boolean}
 */
export function isText(value) {
  return typeof value === "string" && value.length > 0;
}

/**
 * Check for a whole number of zero or more.
 * @param {unknown} value
 * @returns {boolean}
 */
export function isCount(value) {
  return Number.isInteger(value) && value >= 0;
}

/**
 * Check that a URL is a web address that is safe to use as a link.
 * @param {unknown} value
 * @returns {boolean}
 */
export function isWebUrl(value) {
  return typeof value === "string" && WEB_URL_PATTERN.test(value);
}
