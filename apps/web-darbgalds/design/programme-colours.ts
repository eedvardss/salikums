const colours: Record<string, string> = {
  "1420": "var(--chart-1)",
  "2127": "var(--chart-2)",
  af: "var(--chart-3)",
};
export const programmeColour = (program: string) =>
  colours[program] || "var(--chart-4)";
