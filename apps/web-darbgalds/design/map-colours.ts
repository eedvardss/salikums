/** The map draws in WebGL, which needs the value of a colour token, not its name. */
const token = (name: "--ink" | "--mark") =>
  getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/** Colours of what the map marks: the chosen object, the hovered one, measurements and pins. */
export const mapColours = () => ({
  line: token("--ink"),
  selectedFill: { "fill-color": token("--mark"), "fill-opacity": 0.28 },
  hoverFill: { "fill-color": token("--ink"), "fill-opacity": 0.08 },
  measureFill: { "fill-color": token("--mark"), "fill-opacity": 0.28 },
  addressPin: "var(--ink)",
  placePin: "var(--ink)",
});
