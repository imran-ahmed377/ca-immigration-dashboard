/**
 * Draws the insights' SVG charts (SPEC W7, W9): stacked columns of invitations per year,
 * split by program or draw type; a line of scores over time; and a paired chart of scores
 * above invitations, one slot per draw day, on one shared axis. There is no chart library:
 * shapes are built with the DOM, text is set with textContent, and colours come from CSS
 * classes such as "group-cec", so the CSP needs no inline styles.
 *
 * Each chart:
 * - fits its container's width, and redraws when that width changes;
 * - shows a tooltip for the column, round or draw day under the pointer, or for the one
 *   chosen with the arrow keys while the chart has keyboard focus;
 * - has an accessible name. Its values are also in a table beside it (dashboard.js,
 *   oinp-dashboard.js), so the tooltip never holds the only copy of a value.
 */

import { element, svgElement } from "./dom.js";
import { formatCompact, formatMonthYear, formatNumber, formatYear } from "./format.js";
import { dateTicks, labelStep, linearScale, niceTicks } from "./scales.js";

/** Height of each chart, axes included, in pixels. */
const CHART_HEIGHT = 260;

/** Space around the plot for the axis labels, in pixels. */
const MARGIN = Object.freeze({ top: 24, right: 12, bottom: 28, left: 44 });

/** Extra space on the right of a line chart for the latest value's label, in pixels. */
const END_LABEL_SPACE = 36;

/** At most this many ticks on a value axis. */
const VALUE_TICKS = 5;

/** Columns are at most this wide, and take at most this share of their slot. */
const COLUMN_MAX_WIDTH = 24;
const COLUMN_SHARE = 0.6;

/** The gap between stacked parts, in the card's colour, in pixels. */
const SEGMENT_GAP = 2;

/** The rounding at the top of each column, in pixels. */
const CORNER_RADIUS = 4;

/** Room one year label needs, gap included, in pixels. */
const YEAR_LABEL_WIDTH = 40;

/** The part of a label's room that keeps it apart from the next label, in pixels. */
const LABEL_GAP = 8;
const DATE_LABEL_WIDTH = 76;

/**
 * A date label is left out when its tick is closer than this to the plot's left edge,
 * where it would run into the value axis labels, in pixels.
 */
const EDGE_CLEARANCE = 24;

/** Dots mark each round on the line when there are at most this many rounds. */
const MAX_DOTS = 40;
const DOT_RADIUS = 4;

/** The dot on the round under the pointer is larger, so it stands out. */
const ACTIVE_DOT_RADIUS = 6;

/**
 * The paired chart's two panels: the values above, and the counts below, which are shorter
 * and have fewer ticks. Between them is room for the lower panel's title. Each panel's
 * title sits a little above it; the upper panel starts lower than other charts' plots, so
 * its title clears the chart's rounded corner.
 */
const PAIRED_TOP = 36;
const PAIRED_VALUE_HEIGHT = 150;
const PAIRED_COUNT_HEIGHT = 84;
const PANEL_GAP = 44;
const PANEL_TITLE_RISE = 12;
const COUNT_TICKS = 3;

/** The paired chart marks each day's value with a dot only while dots this far apart fit. */
const DOT_SPACING = DOT_RADIUS * 2 + 4;

/** Distance between a label and the mark it names, and between a tooltip and its mark. */
const LABEL_OFFSET = 8;
const TOOLTIP_GAP = 12;

/** Half the height of a line of axis text, to centre it on its tick, in pixels. */
const TEXT_MIDDLE = 4;

/** What each navigation key does to the chosen column or round. */
const KEY_STEPS = Object.freeze({ ArrowLeft: -1, ArrowRight: 1, ArrowDown: -1, ArrowUp: 1 });

/** Each container's ResizeObserver, so drawing again replaces the old one. */
const observers = new WeakMap();

/**
 * @typedef {object} Position
 * @property {number} x Pixels from the chart's left.
 * @property {number} y Pixels from the chart's top.
 */

/**
 * @typedef {object} Plot The area inside the axes, in pixels from the chart's top left.
 * @property {number} left
 * @property {number} right
 * @property {number} top
 * @property {number} bottom
 */

/**
 * @typedef {object} Size
 * @property {number} width In pixels.
 * @property {number} height In pixels.
 */

/**
 * @typedef {object} Stack One column's parts, bottom to top.
 * @property {{group: string, value: number}[]} parts
 */

/**
 * @typedef {object} DayMarks What marks the chosen day of the paired chart.
 * @property {SVGElement} crosshair Across both panels.
 * @property {SVGElement} active The large dot on the day's value.
 * @property {(Position | null)[]} points Each day's value, or null when it has none.
 * @property {SVGElement[]} bars Each day's column.
 */

/**
 * @typedef {object} Frame A chart's whole width and the plot inside it.
 * @property {number} width In pixels.
 * @property {Plot} plot
 */

/**
 * @typedef {object} TooltipRow
 * @property {string} group The group id, which colours the row's key.
 * @property {string} value Shown first and bold: the reader came for the number.
 * @property {string} label What the value is.
 */

/**
 * @typedef {object} Tooltip
 * @property {number} x Where the tooltip points, in pixels from the chart's left.
 * @property {number} y Where the tooltip points, in pixels from the chart's top.
 * @property {string} title
 * @property {TooltipRow[]} rows
 * @property {string} [note]
 */

/**
 * @typedef {object} Hover What the shared hover and keyboard handling needs from a chart.
 * @property {number} count How many columns or rounds the arrow keys step through.
 * @property {(x: number) => number} indexAt The item nearest a position across the chart.
 * @property {(index: number | null) => void} highlight Marks one item, or none.
 * @property {(index: number) => Tooltip} describe What the tooltip shows for an item.
 */

/**
 * @typedef {object} Column
 * @property {string} label The axis label, such as "2026".
 * @property {string} title The tooltip's title, such as "2026, so far".
 * @property {{group: string, name: string, value: number}[]} parts Bottom to top.
 * @property {number} total
 * @property {string} [note] The tooltip's last line; by default, the total.
 */

/**
 * @typedef {object} ColumnChartSpec
 * @property {string} label The chart's accessible name.
 * @property {Column[]} columns Oldest first.
 */

/**
 * Draw stacked columns, one per year, and keep them fitted to the container.
 * @param {HTMLElement} container An empty, positioned element.
 * @param {ColumnChartSpec} chart
 * @returns {void}
 */
export function drawColumnChart(container, chart) {
  mount(container, (width) => columnChart(width, chart));
}

/**
 * @typedef {object} Point
 * @property {number} time The round's date, in milliseconds.
 * @property {number} value The CRS cut-off.
 * @property {string} title The tooltip's title, such as the date.
 * @property {string} note More about the round, such as its number and invitations.
 */

/**
 * @typedef {object} LineChartSpec
 * @property {string} label The chart's accessible name.
 * @property {string} group The group id, which sets the line's colour.
 * @property {string} valueName What the values are, such as "CRS cut-off".
 * @property {Point[]} points Oldest first.
 */

/**
 * Draw one line of values over time, and keep it fitted to the container.
 * @param {HTMLElement} container An empty, positioned element.
 * @param {LineChartSpec} chart
 * @returns {void}
 */
export function drawLineChart(container, chart) {
  mount(container, (width) => lineChart(width, chart));
}

/**
 * @typedef {object} PairedDay One draw day of the paired chart.
 * @property {number} year The day's year, which the axis labels.
 * @property {string} title The tooltip's title, such as the date.
 * @property {number | null} value The upper panel's value, or null when there is none.
 * @property {{group: string, value: number}[]} parts The lower panel's column, bottom to top.
 * @property {TooltipRow[]} rows The tooltip's rows.
 * @property {string} note The tooltip's last line.
 */

/**
 * @typedef {object} PairedChartSpec
 * @property {string} label The chart's accessible name.
 * @property {string} group The group id, which sets the line's colour.
 * @property {string} valueTitle The upper panel's title, such as "Lowest score".
 * @property {string} countTitle The lower panel's title, such as "Invitations".
 * @property {PairedDay[]} days Oldest first.
 */

/**
 * Draw a line of values above columns of counts, one slot per day on a shared axis, and
 * keep them fitted to the container. Two panels, not two scales on one plot, so neither
 * measure's scale can suggest a link the data doesn't have.
 * @param {HTMLElement} container An empty, positioned element.
 * @param {PairedChartSpec} chart
 * @returns {void}
 */
export function drawPairedChart(container, chart) {
  mount(container, (width) => pairedChart(width, chart));
}

/**
 * Show a message in place of a chart, such as when there is nothing to plot.
 * @param {HTMLElement} container The chart's container.
 * @param {string} message
 * @returns {void}
 */
export function showChartMessage(container, message) {
  observers.get(container)?.disconnect();
  observers.delete(container);
  container.replaceChildren(element("p", "chart-message", message));
}

/**
 * Draw a chart now, and again whenever its container changes width.
 * @param {HTMLElement} container
 * @param {(width: number) => Node[]} draw Builds the chart's nodes for a width in pixels.
 * @returns {void}
 */
function mount(container, draw) {
  observers.get(container)?.disconnect();
  let drawnWidth = 0;
  const redraw = () => {
    const width = Math.floor(container.clientWidth);
    if (width > 0 && width !== drawnWidth) {
      drawnWidth = width;
      container.replaceChildren(...draw(width));
    }
  };
  redraw();
  if (typeof ResizeObserver === "function") {
    const observer = new ResizeObserver(() => requestAnimationFrame(redraw));
    observer.observe(container);
    observers.set(container, observer);
  }
}

/**
 * Build the column chart's nodes for one width.
 * @param {number} width In pixels.
 * @param {ColumnChartSpec} chart
 * @returns {Node[]} The SVG and its tooltip.
 */
function columnChart(width, chart) {
  const { columns } = chart;
  const plot = plotArea(width, MARGIN.right);
  const ticks = niceTicks(0, Math.max(...columns.map((c) => c.total)), VALUE_TICKS);
  const y = linearScale(0, ticks[ticks.length - 1], plot.bottom, plot.top);
  const slot = (plot.right - plot.left) / columns.length;
  const columnWidth = Math.min(COLUMN_MAX_WIDTH, slot * COLUMN_SHARE);
  const centre = (/** @type {number} */ i) => plot.left + slot * (i + 0.5);

  const svg = chartSvg(width, chart.label);
  svg.append(valueAxis(plot, ticks, y, formatCompact));
  const bars = columns.map((column, i) => stackedColumn(column, centre(i), columnWidth, y));
  svg.append(...bars, columnLabels(columns, centre, slot, { width, plot }));
  // Only the latest column's total is labelled; the axis, tooltip and table give the rest.
  const last = columns.length - 1;
  const lastTotal = columns[last].total;
  const lastLabel = formatCompact(lastTotal);
  svg.append(markLabel(centre(last), y(lastTotal) - LABEL_OFFSET, "middle", lastLabel));

  const tip = tooltipElement();
  const dimOthers = (/** @type {number | null} */ index) =>
    bars.forEach((bar, i) => bar.classList.toggle("is-dimmed", index !== null && i !== index));
  addHover(svg, tip, {
    count: columns.length,
    indexAt: (x) => clamp(Math.floor((x - plot.left) / slot), 0, last),
    highlight: dimOthers,
    describe: (i) => columnTooltip(columns[i], centre(i) + columnWidth / 2, y(columns[i].total)),
  });
  return [svg, tip];
}

/**
 * Build one stacked column. Parts are separated by a small gap, and only the top part is
 * rounded, so the column sits square on the baseline.
 * @param {Stack} column
 * @param {number} centre The column's centre, in pixels.
 * @param {number} width The column's width, in pixels.
 * @param {(value: number) => number} y The value scale.
 * @returns {SVGElement} A group holding the parts.
 */
function stackedColumn(column, centre, width, y) {
  const group = svgElement("g", "column");
  const visible = column.parts.filter((part) => part.value > 0);
  let below = 0;
  visible.forEach((part, i) => {
    const bottom = y(below);
    below += part.value;
    const isTop = i === visible.length - 1;
    const top = y(below) + (isTop ? 0 : SEGMENT_GAP);
    if (bottom - top > 0) {
      const shape = isTop ? roundedTop : rectPath;
      const d = shape(centre - width / 2, top, width, bottom - top);
      group.append(svgElement("path", `chart-bar group-${part.group}`, { d }));
    }
  });
  return group;
}

/**
 * Describe a column for its tooltip: every group, top of the stack first, then the total.
 * @param {Column} column
 * @param {number} x
 * @param {number} y
 * @returns {Tooltip}
 */
function columnTooltip(column, x, y) {
  const rows = [...column.parts].reverse().map((part) => ({
    group: part.group,
    value: formatNumber(part.value),
    label: part.name,
  }));
  const note = column.note ?? `Total: ${formatNumber(column.total)} invitations`;
  return { x, y, title: column.title, rows, note };
}

/**
 * Build the labels under the columns, skipping some when they would overlap. The latest
 * column is always labelled. A label that would run past the chart's edge is moved in to
 * end at the edge.
 * @param {Column[]} columns
 * @param {(index: number) => number} centre Each column's centre, in pixels.
 * @param {number} slot Each column's share of the width, in pixels.
 * @param {Frame} frame
 * @returns {SVGElement}
 */
function columnLabels(columns, centre, slot, frame) {
  const step = labelStep(slot, YEAR_LABEL_WIDTH);
  const half = (YEAR_LABEL_WIDTH - LABEL_GAP) / 2;
  const group = svgElement("g", "", { "aria-hidden": "true" });
  columns.forEach((column, i) => {
    if ((columns.length - 1 - i) % step !== 0) {
      return;
    }
    const x = centre(i);
    const y = axisTextY(frame.plot);
    if (x + half > frame.width) {
      group.append(axisText(frame.width, y, "end", column.label));
    } else if (x - half < 0) {
      group.append(axisText(0, y, "start", column.label));
    } else {
      group.append(axisText(x, y, "middle", column.label));
    }
  });
  return group;
}

/**
 * Build the line chart's nodes for one width.
 * @param {number} width In pixels.
 * @param {LineChartSpec} chart
 * @returns {Node[]} The SVG and its tooltip.
 */
function lineChart(width, chart) {
  const { points, group } = chart;
  const plot = plotArea(width, MARGIN.right + END_LABEL_SPACE);
  const values = points.map((p) => p.value);
  const ticks = niceTicks(Math.min(...values), Math.max(...values), VALUE_TICKS);
  const y = linearScale(ticks[0], ticks[ticks.length - 1], plot.bottom, plot.top);
  const x = linearScale(points[0].time, points[points.length - 1].time, plot.left, plot.right);
  const xy = points.map((p) => ({ x: x(p.time), y: y(p.value) }));

  const svg = chartSvg(width, chart.label);
  svg.append(valueAxis(plot, ticks, y, formatNumber), dateLabels(points, x, plot));
  const crosshairAt = { y1: plot.top, y2: plot.bottom, visibility: "hidden" };
  const crosshair = svgElement("line", "chart-crosshair", crosshairAt);
  const path = xy.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`);
  svg.append(crosshair, svgElement("path", `chart-line group-${group}`, { d: path.join("") }));
  // A dot per round while they fit; with many rounds, only the latest has one.
  const dotted = points.length <= MAX_DOTS ? xy : [xy[xy.length - 1]];
  svg.append(...dotted.map((p) => dot(p, group, DOT_RADIUS)));
  const end = xy[xy.length - 1];
  const endText = formatNumber(values[values.length - 1]);
  svg.append(markLabel(end.x + LABEL_OFFSET, end.y + TEXT_MIDDLE, "start", endText));
  const active = dot(end, group, ACTIVE_DOT_RADIUS);
  active.setAttribute("visibility", "hidden");
  svg.append(active);

  const tip = tooltipElement();
  addHover(svg, tip, {
    count: points.length,
    indexAt: (pointerX) => nearestIndex(xy, pointerX),
    highlight: (index) => moveMarker(crosshair, active, index === null ? null : xy[index]),
    describe: (i) => lineTooltip(points[i], xy[i], group, chart.valueName),
  });
  return [svg, tip];
}

/**
 * @typedef {object} PairedLayout Where the paired chart's parts go, for one width.
 * @property {number} width In pixels.
 * @property {number} height In pixels.
 * @property {Plot} upper The values' panel.
 * @property {Plot} lower The counts' panel.
 * @property {number} slot Each day's share of the width, in pixels.
 * @property {(index: number) => number} centre Each day's centre, in pixels.
 */

/**
 * Build the paired chart's nodes for one width.
 * @param {number} width In pixels.
 * @param {PairedChartSpec} chart
 * @returns {Node[]} The SVG and its tooltip.
 */
function pairedChart(width, chart) {
  const { days } = chart;
  const layout = pairedLayout(width, days.length);
  const svg = chartSvg(width, chart.label, layout.height);
  const crosshairAt = { y1: layout.upper.top, y2: layout.lower.bottom, visibility: "hidden" };
  const crosshair = svgElement("line", "chart-crosshair", crosshairAt);
  svg.append(yearMarks(days, layout), crosshair);
  const values = valueMarks(chart, layout);
  const counts = countMarks(chart, layout);
  svg.append(...values.nodes, ...counts.nodes);

  const tip = tooltipElement();
  const last = days.length - 1;
  addHover(svg, tip, {
    count: days.length,
    indexAt: (x) => clamp(Math.floor((x - layout.upper.left) / layout.slot), 0, last),
    highlight: (index) => markDay(index, layout, { crosshair, ...values, bars: counts.bars }),
    describe: (i) => {
      const { title, rows, note } = days[i];
      return { x: layout.centre(i), y: values.points[i]?.y ?? counts.tops[i], title, rows, note };
    },
  });
  return [svg, tip];
}

/**
 * Mark one day of the paired chart, or none: the crosshair across both panels, the large
 * dot on its value when it has one, and its column, with the other columns dimmed.
 * @param {number | null} index
 * @param {PairedLayout} layout
 * @param {DayMarks} marks
 * @returns {void}
 */
function markDay(index, layout, marks) {
  marks.bars.forEach((bar, i) => bar.classList.toggle("is-dimmed", index !== null && i !== index));
  const point = index === null ? null : marks.points[index];
  const at = index === null ? null : { x: layout.centre(index), y: point?.y ?? 0 };
  moveMarker(marks.crosshair, marks.active, at);
  if (index !== null && point === null) {
    marks.active.setAttribute("visibility", "hidden");
  }
}

/**
 * Work out where the paired chart's panels and day slots go.
 * @param {number} width In pixels.
 * @param {number} count How many days there are.
 * @returns {PairedLayout}
 */
function pairedLayout(width, count) {
  const left = MARGIN.left;
  const right = Math.max(left + 1, width - MARGIN.right - END_LABEL_SPACE);
  const upper = { left, right, top: PAIRED_TOP, bottom: PAIRED_TOP + PAIRED_VALUE_HEIGHT };
  const lowerTop = upper.bottom + PANEL_GAP;
  const lower = { left, right, top: lowerTop, bottom: lowerTop + PAIRED_COUNT_HEIGHT };
  const slot = (right - left) / Math.max(1, count);
  const centre = (/** @type {number} */ i) => left + slot * (i + 0.5);
  return { width, height: lower.bottom + MARGIN.bottom, upper, lower, slot, centre };
}

/**
 * Build the upper panel: its title, value axis and line. A day without a value has no
 * point, and the line runs on to the next day that has one.
 * @param {PairedChartSpec} chart
 * @param {PairedLayout} layout
 * @returns {{nodes: SVGElement[], points: (Position | null)[], active: SVGElement}}
 */
function valueMarks(chart, layout) {
  const plot = layout.upper;
  const active = dot({ x: 0, y: 0 }, chart.group, ACTIVE_DOT_RADIUS);
  active.setAttribute("visibility", "hidden");
  const values = chart.days.flatMap((day) => (day.value === null ? [] : [day.value]));
  if (values.length === 0) {
    const points = chart.days.map(() => null);
    return { nodes: [panelTitle(plot, chart.valueTitle)], points, active };
  }
  const ticks = niceTicks(Math.min(...values), Math.max(...values), VALUE_TICKS);
  const y = linearScale(ticks[0], ticks[ticks.length - 1], plot.bottom, plot.top);
  const points = chart.days.map((day, i) =>
    day.value === null ? null : { x: layout.centre(i), y: y(day.value) },
  );
  const xy = /** @type {Position[]} */ (points.filter((point) => point !== null));
  const path = xy.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`);
  const nodes = [panelTitle(plot, chart.valueTitle), valueAxis(plot, ticks, y, formatNumber)];
  nodes.push(svgElement("path", `chart-line group-${chart.group}`, { d: path.join("") }));
  // A dot per day while the dots fit apart; otherwise only the latest has one.
  const dotted = layout.slot >= DOT_SPACING && xy.length <= MAX_DOTS ? xy : [xy[xy.length - 1]];
  nodes.push(...dotted.map((p) => dot(p, chart.group, DOT_RADIUS)));
  const end = xy[xy.length - 1];
  const endText = formatNumber(values[values.length - 1]);
  nodes.push(markLabel(end.x + LABEL_OFFSET, end.y + TEXT_MIDDLE, "start", endText), active);
  return { nodes, points, active };
}

/**
 * Build the lower panel: its title, count axis, and one stacked column per day. Only the
 * latest column's total is labelled; the axis, tooltip and table give the rest.
 * @param {PairedChartSpec} chart
 * @param {PairedLayout} layout
 * @returns {{nodes: SVGElement[], bars: SVGElement[], tops: number[]}}
 */
function countMarks(chart, layout) {
  const plot = layout.lower;
  const totals = chart.days.map((day) => day.parts.reduce((sum, part) => sum + part.value, 0));
  const ticks = niceTicks(0, Math.max(1, ...totals), COUNT_TICKS);
  const y = linearScale(0, ticks[ticks.length - 1], plot.bottom, plot.top);
  const width = Math.min(COLUMN_MAX_WIDTH, layout.slot * COLUMN_SHARE);
  const bars = chart.days.map((day, i) => stackedColumn(day, layout.centre(i), width, y));
  const nodes = [panelTitle(plot, chart.countTitle), valueAxis(plot, ticks, y, formatCompact)];
  nodes.push(...bars);
  // Beside the latest column, like the line's end label, so a taller column just before
  // it can't run into the label.
  const last = totals.length - 1;
  if (totals[last] > 0) {
    const x = layout.centre(last) + width / 2 + LABEL_GAP / 2;
    const at = Math.min(y(totals[last]) + TEXT_MIDDLE, plot.bottom);
    nodes.push(markLabel(x, at, "start", formatCompact(totals[last])));
  }
  return { nodes, bars, tops: totals.map((total) => y(total)) };
}

/**
 * Build the paired chart's years: a divider in each panel where a new year's days start,
 * and each year's label under the middle of its days. Labels are placed from the latest
 * back, so the latest year is always labelled, and one that would overlap is left out.
 * @param {PairedDay[]} days Oldest first.
 * @param {PairedLayout} layout
 * @returns {SVGElement}
 */
function yearMarks(days, layout) {
  const { upper, lower, slot } = layout;
  const group = svgElement("g", "", { "aria-hidden": "true" });
  const spans = yearSpans(days);
  for (const span of spans.slice(1)) {
    const x = Math.round(upper.left + slot * span.from) + 0.5;
    for (const plot of [upper, lower]) {
      const at = { x1: x, x2: x, y1: plot.top, y2: plot.bottom };
      group.append(svgElement("line", "chart-grid", at));
    }
  }
  const half = (YEAR_LABEL_WIDTH - LABEL_GAP) / 2;
  let limit = Infinity;
  for (const span of spans.reverse()) {
    const middle = upper.left + (slot * (span.from + span.to + 1)) / 2;
    const x = clamp(middle, half, layout.width - half);
    if (x + half + LABEL_GAP <= limit) {
      group.append(axisText(x, axisTextY(lower), "middle", String(span.year)));
      limit = x - half;
    }
  }
  return group;
}

/**
 * Group days into runs of the same year.
 * @param {PairedDay[]} days Oldest first.
 * @returns {{year: number, from: number, to: number}[]} Each year's first and last index.
 */
function yearSpans(days) {
  const spans = [];
  days.forEach((day, i) => {
    const last = spans[spans.length - 1];
    if (last !== undefined && last.year === day.year) {
      last.to = i;
    } else {
      spans.push({ year: day.year, from: i, to: i });
    }
  });
  return spans;
}

/**
 * Create a panel's title, above the panel at the chart's left edge.
 * @param {Plot} plot
 * @param {string} text
 * @returns {SVGElement}
 */
function panelTitle(plot, text) {
  const attributes = { x: 0, y: plot.top - PANEL_TITLE_RISE, "aria-hidden": "true" };
  const node = svgElement("text", "chart-panel-title", attributes);
  node.textContent = text;
  return node;
}

/**
 * Describe one round for the line chart's tooltip.
 * @param {Point} point
 * @param {Position} at Where the round is drawn.
 * @param {string} group
 * @param {string} valueName What the value is, such as "CRS cut-off".
 * @returns {Tooltip}
 */
function lineTooltip(point, at, group, valueName) {
  const rows = [{ group, value: formatNumber(point.value), label: valueName }];
  return { x: at.x, y: at.y, title: point.title, rows, note: point.note };
}

/**
 * Show the crosshair and the large dot at a round, or hide them.
 * @param {SVGElement} crosshair
 * @param {SVGElement} marker
 * @param {Position | null} at The round's position, or null to hide.
 * @returns {void}
 */
function moveMarker(crosshair, marker, at) {
  const visibility = at === null ? "hidden" : "visible";
  crosshair.setAttribute("visibility", visibility);
  marker.setAttribute("visibility", visibility);
  if (at !== null) {
    crosshair.setAttribute("x1", String(at.x));
    crosshair.setAttribute("x2", String(at.x));
    marker.setAttribute("cx", String(at.x));
    marker.setAttribute("cy", String(at.y));
  }
}

/**
 * Build the date labels under a line chart, as many as fit.
 * @param {Point[]} points Oldest first.
 * @param {(time: number) => number} x The time scale.
 * @param {Plot} plot
 * @returns {SVGElement}
 */
function dateLabels(points, x, plot) {
  const maxTicks = Math.max(1, Math.floor((plot.right - plot.left) / DATE_LABEL_WIDTH));
  const ticks = dateTicks(points[0].time, points[points.length - 1].time, maxTicks);
  const group = svgElement("g", "", { "aria-hidden": "true" });
  for (const tick of ticks.filter((t) => x(t.time) >= plot.left + EDGE_CLEARANCE)) {
    const date = new Date(tick.time);
    const text = tick.yearly ? formatYear(date) : formatMonthYear(date);
    group.append(axisText(x(tick.time), axisTextY(plot), "middle", text));
  }
  return group;
}

/**
 * Find the round drawn nearest to a position across the chart.
 * @param {Position[]} xy Positions, left to right.
 * @param {number} x
 * @returns {number} The round's index.
 */
function nearestIndex(xy, x) {
  let best = 0;
  xy.forEach((p, i) => {
    if (Math.abs(p.x - x) < Math.abs(xy[best].x - x)) {
      best = i;
    }
  });
  return best;
}

/**
 * Return the baseline of the labels under the plot.
 * @param {Plot} plot
 * @returns {number}
 */
function axisTextY(plot) {
  return plot.bottom + MARGIN.bottom - LABEL_OFFSET;
}

/**
 * Work out where the plot sits inside a chart of a given width.
 * @param {number} width In pixels.
 * @param {number} right Space to leave on the right, in pixels.
 * @returns {Plot}
 */
function plotArea(width, right) {
  return {
    left: MARGIN.left,
    right: Math.max(MARGIN.left + 1, width - right),
    top: MARGIN.top,
    bottom: CHART_HEIGHT - MARGIN.bottom,
  };
}

/**
 * Create the chart's SVG. Keyboard users can focus it and step through it with the arrows.
 * @param {number} width In pixels.
 * @param {string} label The accessible name.
 * @param {number} [height] In pixels.
 * @returns {SVGElement}
 */
function chartSvg(width, label, height = CHART_HEIGHT) {
  return svgElement("svg", "chart-svg", {
    width,
    height,
    viewBox: `0 0 ${width} ${height}`,
    role: "img",
    "aria-label": label,
    tabindex: 0,
  });
}

/**
 * Build the value axis: a gridline and a label for each tick, with the lowest as the baseline.
 * @param {Plot} plot
 * @param {number[]} ticks Ascending.
 * @param {(value: number) => number} y The value scale.
 * @param {(value: number) => string} format Formats a tick's label.
 * @returns {SVGElement}
 */
function valueAxis(plot, ticks, y, format) {
  const group = svgElement("g", "", { "aria-hidden": "true" });
  ticks.forEach((tick, i) => {
    const at = Math.round(y(tick)) + 0.5;
    const className = i === 0 ? "chart-baseline" : "chart-grid";
    group.append(svgElement("line", className, { x1: plot.left, x2: plot.right, y1: at, y2: at }));
    group.append(axisText(plot.left - LABEL_OFFSET, at + TEXT_MIDDLE, "end", format(tick)));
  });
  return group;
}

/**
 * Create a line of axis text.
 * @param {number} x
 * @param {number} y The text's baseline.
 * @param {"start" | "middle" | "end"} anchor Which end of the text sits at x.
 * @param {string} text
 * @returns {SVGElement}
 */
function axisText(x, y, anchor, text) {
  const node = svgElement("text", "chart-tick", { x, y, "text-anchor": anchor });
  node.textContent = text;
  return node;
}

/**
 * Create a value label beside a mark, such as the latest total.
 * @param {number} x
 * @param {number} y The text's baseline.
 * @param {"start" | "middle" | "end"} anchor
 * @param {string} text
 * @returns {SVGElement}
 */
function markLabel(x, y, anchor, text) {
  const attributes = { x, y, "text-anchor": anchor, "aria-hidden": "true" };
  const node = svgElement("text", "chart-value", attributes);
  node.textContent = text;
  return node;
}

/**
 * Create a round's dot, with a ring in the card's colour so it stands out from the line.
 * @param {Position} at
 * @param {string} group The group id, which sets the colour.
 * @param {number} radius In pixels.
 * @returns {SVGElement}
 */
function dot(at, group, radius) {
  return svgElement("circle", `chart-dot group-${group}`, { cx: at.x, cy: at.y, r: radius });
}

/**
 * Draw a rectangle as a path.
 * @param {number} x
 * @param {number} y
 * @param {number} width
 * @param {number} height
 * @returns {string} The path's d attribute.
 */
function rectPath(x, y, width, height) {
  return `M${x},${y}h${width}v${height}h${-width}Z`;
}

/**
 * Draw a rectangle with rounded top corners as a path.
 * @param {number} x
 * @param {number} y
 * @param {number} width
 * @param {number} height
 * @returns {string} The path's d attribute.
 */
function roundedTop(x, y, width, height) {
  const r = Math.min(CORNER_RADIUS, width / 2, height);
  return (
    `M${x},${y + height}V${y + r}Q${x},${y} ${x + r},${y}` +
    `H${x + width - r}Q${x + width},${y} ${x + width},${y + r}V${y + height}Z`
  );
}

/**
 * Create a chart's tooltip, hidden until a column or round is chosen. Screen readers skip
 * it, because the table beside the chart holds the same values.
 * @returns {HTMLElement}
 */
function tooltipElement() {
  const tip = element("div", "chart-tooltip");
  tip.setAttribute("aria-hidden", "true");
  tip.hidden = true;
  return tip;
}

/**
 * Show a tooltip for the column or round under the pointer, or chosen with the keyboard.
 * @param {SVGElement} svg
 * @param {HTMLElement} tip
 * @param {Hover} hover
 * @returns {void}
 */
function addHover(svg, tip, hover) {
  let active = null;
  const choose = (/** @type {number | null} */ index) => {
    active = index;
    hover.highlight(index);
    tip.hidden = index === null;
    if (index !== null) {
      const size = { width: Number(svg.getAttribute("width")), height: svg.height.baseVal.value };
      showTooltip(tip, hover.describe(index), size);
    }
  };
  const pointerX = (/** @type {PointerEvent} */ event) =>
    event.clientX - svg.getBoundingClientRect().left;
  svg.addEventListener("pointermove", (event) => choose(hover.indexAt(pointerX(event))));
  svg.addEventListener("pointerdown", (event) => choose(hover.indexAt(pointerX(event))));
  svg.addEventListener("pointerleave", () => choose(null));
  svg.addEventListener("focus", () => choose(active ?? hover.count - 1));
  svg.addEventListener("blur", () => choose(null));
  svg.addEventListener("keydown", (event) => {
    const next = nextIndex(event.key, active, hover.count);
    if (next !== null) {
      event.preventDefault();
      choose(next);
    }
  });
}

/**
 * Work out which item a key moves to.
 * @param {string} key The KeyboardEvent's key.
 * @param {number | null} active The item chosen now, if any.
 * @param {number} count How many items there are.
 * @returns {number | null} The new item, or null if the key doesn't move.
 */
function nextIndex(key, active, count) {
  if (key === "Home") {
    return 0;
  }
  if (key === "End") {
    return count - 1;
  }
  const step = KEY_STEPS[key];
  if (step === undefined) {
    return null;
  }
  return clamp((active ?? count - 1) + step, 0, count - 1);
}

/**
 * Fill a tooltip and place it beside its mark, flipping to the left near the right edge.
 * @param {HTMLElement} tip
 * @param {Tooltip} content
 * @param {Size} chart The chart's size.
 * @returns {void}
 */
function showTooltip(tip, content, chart) {
  const rows = element("ul", "tooltip-rows");
  for (const row of content.rows) {
    const item = element("li");
    const key = element("span", `tooltip-key group-${row.group}`);
    item.append(key, element("strong", undefined, row.value), ` ${row.label}`);
    rows.append(item);
  }
  tip.replaceChildren(element("p", "tooltip-title", content.title), rows);
  if (content.note !== undefined) {
    tip.append(element("p", "tooltip-note", content.note));
  }
  const fitsRight = content.x + TOOLTIP_GAP + tip.offsetWidth <= chart.width;
  const left = fitsRight ? content.x + TOOLTIP_GAP : content.x - TOOLTIP_GAP - tip.offsetWidth;
  const top = clamp(content.y - tip.offsetHeight / 2, 0, chart.height - tip.offsetHeight);
  // CSSOM positioning: the CSP blocks style attributes in markup, but not this.
  tip.style.left = `${Math.max(0, left)}px`;
  tip.style.top = `${top}px`;
}

/**
 * Keep a number within limits.
 * @param {number} value
 * @param {number} min
 * @param {number} max
 * @returns {number}
 */
function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}
