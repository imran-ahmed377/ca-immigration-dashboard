/**
 * Small helpers for building the page's elements, shared by render.js, charts.js and
 * dashboard.js. Text is only ever set with textContent, so markup in data shows as plain
 * text (CLAUDE.md hard rules).
 */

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
 * @throws {Error} If index.html has no element with this id.
 */
export function byId(id) {
  const found = document.getElementById(id);
  if (found === null) {
    throw new Error(`index.html has no element with id "${id}"`);
  }
  return found;
}
