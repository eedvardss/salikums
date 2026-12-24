// One green per programme, darkest for the oldest; the lightest takes dark text.
const colours: Record<string, { background: string; text: string }> = {
  "1420": { background: "#246b57", text: "#fff" },
  "2127": { background: "#4f9a83", text: "#fff" },
  af: { background: "#a9cfc1", text: "#1d1d1f" },
};
const otherProgramme = { background: "#c9c4b9", text: "#1d1d1f" };

export const programmeColour = (program: string) =>
  (colours[program] || otherProgramme).background;
/** Readable on top of the programme's colour. */
export const programmeTextColour = (program: string) =>
  (colours[program] || otherProgramme).text;
