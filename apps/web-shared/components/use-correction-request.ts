import { useState } from "react";

const kinds = {
  data: "Datu kļūda",
  identity: "Kļūdains personu sasaistījums",
  privacy: "Personas datu tiesību pieprasījums",
};
export const requestKinds = Object.entries(kinds).map(([value, label]) => ({
  value,
  label,
}));

/** A correction request in the making: its fields and the message they add up to. */
export function useCorrectionRequest(company: string, email?: string) {
  const [kind, setKind] = useState("data");
  const [reference, setReference] = useState(
    company ? `/company/${company}` : "",
  );
  const [description, setDescription] = useState("");
  const subject = `Salikums: ${kinds[kind as keyof typeof kinds]}`;
  const message = `${subject}\nLapa vai ieraksts: ${reference.trim() || "Nav norādīts"}\n\n${description.trim()}\n\nLūdzu, informējiet par pieprasījuma izskatīšanu.`;
  return {
    kind,
    setKind,
    reference,
    setReference,
    description,
    setDescription,
    /** The finished text; null until the problem is described. */
    message: description.trim() ? message : null,
    mailto:
      email && description.trim()
        ? `mailto:${email}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(message)}`
        : null,
  };
}
