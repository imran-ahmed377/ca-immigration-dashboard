/**
 * Small helpers for building the pages' elements, shared by the modules that fill them.
 * Text is only ever set with textContent, so markup in data shows as plain text (CLAUDE.md
 * hard rules).
 */

import { isWebUrl } from "./data.js";

/** The namespace SVG elements must be created in. */
const SVG_NS = "http://www.w3.org/2000/svg";

/**
 * Create an element with an optional class and text.
 * @param {string} tagName
 * @param {string} [className]
 * @param {string} [text] Set with textContent, so any markup in it shows as plain text.
 * @returns {HTMLElement}
 */
export function element(tagName, className, text) {
  const node = document.createElement(tagName);
  if (className !== undefined) {
    node.className = className;
  }
  if (text !== undefined) {
    node.textContent = text;
  }
  return node;
}

/**
 * Create an SVG element with a class and attributes.
 * @param {string} tagName
 * @param {string} className One or more classes; empty for none.
 * @param {Object<string, string | number>} [attributes] Geometry and ARIA attributes. Never
 *   event handlers or styles: the CSP blocks inline styles, and CSS classes set colours.
 * @returns {SVGElement}
 */
export function svgElement(tagName, className, attributes = {}) {
  const node = document.createElementNS(SVG_NS, tagName);
  if (className !== "") {
    node.setAttribute("class", className);
  }
  for (const [name, value] of Object.entries(attributes)) {
    node.setAttribute(name, String(value));
  }
  return node;
}

/**
 * Find an element the page must have.
 * @param {string} id
 * @returns {HTMLElement}
 * @throws {Error} If the page has no element with this id.
 */
export function byId(id) {
  const found = document.getElementById(id);
  if (found === null) {
    throw new Error(`The page has no element with id "${id}"`);
  }
  return found;
}

/**
 * Link to a URL from the data, or show plain text if the URL isn't a web address.
 * @param {unknown} url
 * @param {string} text
 * @param {string} [className] A class for the link. Plain text never gets it.
 * @returns {HTMLElement}
 */
export function linkOrText(url, text, className) {
  if (!isWebUrl(url)) {
    return element("span", undefined, text);
  }
  const link = element("a", className, text);
  link.href = url;
  return link;
}

/**
 * Create a <time> element whose machine-readable value is the original string.
 * @param {string} value A date or timestamp from the data.
 * @param {string} text What the visitor sees.
 * @param {string} [title] Shown on hover.
 * @returns {HTMLTimeElement}
 */
export function timeElement(value, text, title) {
  const time = element("time", undefined, text);
  time.dateTime = value;
  if (title !== undefined) {
    time.title = title;
  }
  return time;
}
