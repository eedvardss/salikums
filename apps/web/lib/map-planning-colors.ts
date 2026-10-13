import type { ExpressionSpecification } from "maplibre-gl";

/**
 * Colour families for the TAPIS planning layers. Encumbrances (apgrūtinājumi)
 * are grouped by the official classifier code (MK noteikumi par apgrūtinājumu
 * klasifikatoru); special-condition areas (TIN) by their published group name.
 * Each tile feature carries `code` and `category_group` from the local import.
 */
export type Palette = {
  expression: ExpressionSpecification;
  legend: [label: string, color: string][];
};

const RESTRICTION_FAMILIES: {
  label: string;
  color: string;
  /** Classifier code prefixes; the most specific (longest) match wins. */
  prefixes: string[];
}[] = [
  {
    label: "Applūstošās teritorijas",
    color: "#5aa6d6",
    prefixes: ["7311020400"],
  },
  {
    label: "Ūdeņu un krasta aizsargjoslas",
    color: "#1f5f99",
    prefixes: ["731101", "731102", "731105", "731107", "731109"],
  },
  {
    label: "Inženiertīkli",
    color: "#d9822b",
    prefixes: [
      "731201",
      "731202",
      "731204",
      "731205",
      "731206",
      "731208",
      "731209",
    ],
  },
  {
    label: "Ceļi un dzelzceļš",
    color: "#8a6d4f",
    prefixes: ["731203"],
  },
  {
    label: "Daba un meži",
    color: "#3f8a4f",
    prefixes: ["731108", "731304", "731308", "731310", "731311", "731312"],
  },
  {
    label: "Kultūras mantojums",
    color: "#7b4fa0",
    prefixes: ["731401", "731402", "731314"],
  },
  {
    label: "Sanitārās zonas (kapsētas, atkritumi)",
    color: "#a2483a",
    prefixes: ["731606", "731608", "731609"],
  },
];
const OTHER_RESTRICTION = "#7d7a73";

function restrictionPalette(): Palette {
  // Longest prefixes first, so the flood code wins over its water family.
  const rules = RESTRICTION_FAMILIES.flatMap((family) =>
    family.prefixes.map((prefix) => ({ prefix, color: family.color })),
  ).toSorted((a, b) => b.prefix.length - a.prefix.length);
  const code: ExpressionSpecification = ["to-string", ["get", "code"]];
  const expression = ["case"] as unknown[];
  for (const { prefix, color } of rules)
    expression.push(["==", ["slice", code, 0, prefix.length], prefix], color);
  expression.push(OTHER_RESTRICTION);
  return {
    expression: expression as ExpressionSpecification,
    legend: [
      ...RESTRICTION_FAMILIES.map(
        (family) => [family.label, family.color] as [string, string],
      ),
      ["Citi apgrūtinājumi", OTHER_RESTRICTION],
    ],
  };
}

const SPECIAL_GROUPS: [group: string, label: string, color: string][] = [
  [
    "Vietējas nozīmes lauksaimniecības teritorija",
    "Lauksaimniecības teritorija",
    "#b39b2e",
  ],
  [
    "Vietējas nozīmes kultūrvēsturiskā un dabas teritorija",
    "Kultūrvēsturiska un dabas teritorija",
    "#7b4fa0",
  ],
  ["Ainaviski vērtīga teritorija", "Ainaviski vērtīga teritorija", "#3f8a4f"],
  [
    "Nacionālas un vietējas nozīmes infrastruktūras attīstības teritorija",
    "Infrastruktūras attīstība",
    "#d9822b",
  ],
  ["Degradēta teritorija", "Degradēta teritorija", "#b23a2b"],
  [
    "Teritorija, kurai izstrādājams detālplānojums",
    "Jāizstrādā detālplānojums",
    "#1f7f8c",
  ],
  [
    "Teritorija, kurai izstrādājams lokālplānojums",
    "Jāizstrādā lokālplānojums",
    "#2a64a8",
  ],
];
const OTHER_SPECIAL = "#7d7a73";

function specialPalette(): Palette {
  const expression = ["match", ["get", "category_group"]] as unknown[];
  for (const [group, , color] of SPECIAL_GROUPS) expression.push(group, color);
  expression.push(OTHER_SPECIAL);
  return {
    expression: expression as ExpressionSpecification,
    legend: [
      ...SPECIAL_GROUPS.map(
        ([, label, color]) => [label, color] as [string, string],
      ),
      ["Cita teritorija ar īpašiem noteikumiem", OTHER_SPECIAL],
    ],
  };
}

export const PLANNING_PALETTES: Partial<Record<string, Palette>> = {
  restrictions: restrictionPalette(),
  specialConditions: specialPalette(),
};
