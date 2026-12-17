---
paths:
  - "site/**/*.html"
  - "site/**/*.css"
  - "site/**/*.js"
---
# Frontend rules

## Stack
- Use plain HTML, CSS, and JavaScript ES modules. No framework, build step, third-party JavaScript, or CDN.
- Start every file with a header comment that explains its purpose.
- Give every JavaScript function a JSDoc comment with parameter and return types.
- Use named constants instead of magic numbers, and CSS custom properties for colours and spacing.

## Security
- Treat everything in `site/data/` as untrusted, because it comes from external feeds.
- Render external text with `textContent`, never `innerHTML`, `outerHTML`, or `insertAdjacentHTML`.
- Before using a URL from the data as a link, check that it starts with `https://` or `http://`.

## Behaviour
- Give every section a loading, empty, and error state (SPEC W6). One failed JSON file must not break the other sections.
- Keep filter state in the URL query string (SPEC W4).
- Format dates and numbers with `Intl`, through `assets/format.js`.
- Keep logic that doesn't need the page in pure functions, and test it in `tests/js/` with `node:test` (no npm packages). A module the tests import must not touch the DOM when it loads.
- Use relative paths for assets and data, because GitHub Pages serves the site from a subfolder.
- Don't let the page jump while it loads: content near the top that arrives later holds its space while loading, as the draws do (docs/ARCHITECTURE.md, D23).
- When you add or remove a module, update the `modulepreload` links in each page that loads it (`index.html`, `oinp.html`). A test checks them.

## Charts
- Draw charts as SVG with the helpers in `assets/dom.js`. No chart library.
- Set sizes and positions through CSSOM properties such as `node.style.width`, never a `style` attribute, which the CSP blocks.
- Take series colours from the `--color-series-*` tokens, in their order. Before adding a colour or changing the order, check the palette for colour blindness again (docs/ARCHITECTURE.md, D19).
- Give every chart a one-sentence summary and a table view, so colour and tooltips are never the only way to read a value.

## Accessibility
- Use semantic HTML, with a visible label or accessible name on every control.
- Make everything usable by keyboard, with a visible focus style.
- Meet WCAG 2.1 AA contrast, and never use colour alone to carry meaning.
- Design mobile-first, and check the layout at 360 px wide.

## Look
- Keep the site visibly unofficial and unlike government websites: no Canada.ca colours, wordmarks, or layouts. The header says "Unofficial".
- The site's icon is white "CA" on a red tile, in the header and as the favicon. Both take their red from `--color-app-icon-start` and `--color-app-icon-end` (docs/ARCHITECTURE.md, D20).
- Follow the app-store style in `styles.css` (cards, pills, large titles). Build styled controls from real form elements, as the segmented control and tag chips do.
