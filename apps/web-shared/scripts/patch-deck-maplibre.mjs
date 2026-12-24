// deck.gl 9.4 uses the removed MapLibre 5 `map.transform.height` property.
// MapLibre 6 supplies near/far planes to custom layers. Use public CSS canvas
// height to normalize them. Keep this tiny version-checked patch reproducible
// until deck.gl includes upstream MapLibre 6 compatibility.
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
const file = fileURLToPath(
  new URL(
    "../../../node_modules/@deck.gl/mapbox/dist/deck-utils.js",
    import.meta.url,
  ),
);
let code = readFileSync(file, "utf8");
if (code.includes("map.transform.height")) {
  code = code
    .replaceAll("map.transform.height", "map.getCanvas().clientHeight")
    .replaceAll("map.transform._nearZ", "map.transform?._nearZ")
    .replaceAll("map.transform._farZ", "map.transform?._farZ")
    .replaceAll("map.transform.elevation", "map.transform?.elevation");
  writeFileSync(file, code);
  console.log(
    "Applied deck.gl / MapLibre 6 public-viewport compatibility patch",
  );
} else if (!code.includes("map.getCanvas().clientHeight")) {
  throw new Error(
    "Review deck.gl compatibility patch against the new installed version",
  );
}
