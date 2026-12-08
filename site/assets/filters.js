/**
 * News filters (SPEC W4): jurisdiction, tags, and free-text search. The state lives in
 * the URL query string, so a filtered view can be shared.
 *
 * The URL uses jurisdiction=<id>, tag=<tag> once per selected tag, and q=<text>.
 * Default values are left out, so the unfiltered page has no query string.
 *
 * Every function except readFilters, writeFilters, and jurisdictionChoices is pure and
 * never touches the page, so tests/js/filters.test.mjs can test it under Node.
 */

/** The jurisdiction value that means "every jurisdiction". */
export const ALL = "all";

/** Query parameter names. They match the form controls' name attributes. */
export const PARAMS = Object.freeze({ jurisdiction: "jurisdiction", tag: "tag", query: "q" });

/** Longest search text kept. It matches the search box's maxlength in index.html. */
export const MAX_QUERY_LENGTH = 200;

/** Accents and other combining marks, removed so that "quebec" also finds "Québec". */
const COMBINING_MARKS = /\p{M}/gu;

/** The whitespace between search words. */
const WHITESPACE = /\s+/;

/**
 * @typedef {object} Filters
 * @property {string} jurisdiction ALL, or the one jurisdiction to show.
 * @property {string[]} tags Selected tags. An item matches if it has any of them.
 * @property {string} query Search text. An item matches if its title and summary contain
 *   every word.
 */

/**
 * @typedef {object} AllowedValues
 * @property {string[]} jurisdictions The jurisdiction choices on the page, including ALL.
 * @property {string[]} tags The tags that appear in the news, in display order.
 */

/**
 * @typedef {object} FilterableItem
 * @property {string} jurisdiction
 * @property {string[]} tags
 * @property {string} title
 * @property {string} [summary]
 */

/**
 * Read filters from a URL query string, dropping values the page doesn't offer.
 * @param {string} search A query string such as "?jurisdiction=ontario&tag=oinp".
 * @param {AllowedValues} allowed
 * @returns {Filters}
 */
export function parseFilters(search, allowed) {
  const params = new URLSearchParams(search);
  const jurisdiction = params.get(PARAMS.jurisdiction);
  const requested = new Set(params.getAll(PARAMS.tag));
  return {
    jurisdiction: allowed.jurisdictions.includes(jurisdiction) ? jurisdiction : ALL,
    tags: allowed.tags.filter((tag) => requested.has(tag)),
    query: (params.get(PARAMS.query) ?? "").slice(0, MAX_QUERY_LENGTH),
  };
}

/**
 * Build the URL query string for filters, leaving out default values.
 * @param {Filters} filters
 * @returns {string} An empty string when nothing is filtered, otherwise "?" and the parameters.
 */
export function filtersToSearch(filters) {
  const params = new URLSearchParams();
  if (filters.jurisdiction !== ALL) {
    params.set(PARAMS.jurisdiction, filters.jurisdiction);
  }
  for (const tag of filters.tags) {
    params.append(PARAMS.tag, tag);
  }
  const query = filters.query.trim();
  if (query !== "") {
    params.set(PARAMS.query, query);
  }
  const search = params.toString();
  return search === "" ? "" : `?${search}`;
}

/**
 * Check whether any filter would hide something.
 * @param {Filters} filters
 * @returns {boolean}
 */
export function isFiltered(filters) {
  return (
    filters.jurisdiction !== ALL || filters.tags.length > 0 || searchWords(filters.query).length > 0
  );
}

/**
 * Check whether a news item passes every filter.
 * @param {FilterableItem} item
 * @param {Filters} filters
 * @returns {boolean}
 */
export function matchesFilters(item, filters) {
  if (filters.jurisdiction !== ALL && item.jurisdiction !== filters.jurisdiction) {
    return false;
  }
  if (filters.tags.length > 0 && !filters.tags.some((tag) => item.tags.includes(tag))) {
    return false;
  }
  const words = searchWords(filters.query);
  const text = normalizeText(`${item.title} ${item.summary ?? ""}`);
  return words.every((word) => text.includes(word));
}

/**
 * List the tags used by any item, each once, in alphabetical order.
 * @param {FilterableItem[]} items
 * @returns {string[]}
 */
export function availableTags(items) {
  return [...new Set(items.flatMap((item) => item.tags))].sort();
}

/**
 * Fold text for searching: lower case, without accents.
 * @param {string} text
 * @returns {string}
 */
export function normalizeText(text) {
  return text.normalize("NFD").replace(COMBINING_MARKS, "").toLowerCase();
}

/**
 * Split search text into folded words.
 * @param {string} query
 * @returns {string[]}
 */
function searchWords(query) {
  return normalizeText(query)
    .split(WHITESPACE)
    .filter((word) => word !== "");
}

/**
 * Read the filters from the form's current values.
 * @param {HTMLFormElement} form The news filter form.
 * @returns {Filters}
 */
export function readFilters(form) {
  const data = new FormData(form);
  return {
    jurisdiction: String(data.get(PARAMS.jurisdiction) ?? ALL),
    tags: data.getAll(PARAMS.tag).map(String),
    query: String(data.get(PARAMS.query) ?? "").slice(0, MAX_QUERY_LENGTH),
  };
}

/**
 * Set the form's controls to match filters.
 * @param {HTMLFormElement} form The news filter form.
 * @param {Filters} filters
 * @returns {void}
 */
export function writeFilters(form, filters) {
  for (const radio of form.querySelectorAll(`input[name="${PARAMS.jurisdiction}"]`)) {
    radio.checked = radio.value === filters.jurisdiction;
  }
  for (const box of form.querySelectorAll(`input[name="${PARAMS.tag}"]`)) {
    box.checked = filters.tags.includes(box.value);
  }
  form.elements.namedItem(PARAMS.query).value = filters.query;
}

/**
 * List the jurisdiction choices the form offers, so the URL can't ask for any other.
 * @param {HTMLFormElement} form The news filter form.
 * @returns {string[]}
 */
export function jurisdictionChoices(form) {
  const radios = form.querySelectorAll(`input[name="${PARAMS.jurisdiction}"]`);
  return [...radios].map((radio) => radio.value);
}
