"use client";

import { useId, useState } from "react";
import Select from "@shared/components/select";
import CopyButton from "@shared/components/copy-button";
import styles from "./correction-request.module.css";

const kinds: Record<string, string> = {
  data: "Datu kļūda",
  identity: "Kļūdains personu sasaistījums",
  privacy: "Personas datu tiesību pieprasījums",
};

/** Puts a correction request into words; the visitor sends it themselves. */
export default function CorrectionRequest({
  company = "",
  email,
  lead,
}: {
  company?: string;
  email?: string;
  lead: string;
}) {
  const id = useId();
  const [kind, setKind] = useState("data");
  const [reference, setReference] = useState(
    company ? `/company/${company}` : "",
  );
  const [description, setDescription] = useState("");
  const subject = `Salikums: ${kinds[kind]}`;
  const body = `${subject}\nLapa vai ieraksts: ${reference.trim() || "Nav norādīts"}\n\n${description.trim()}\n\nLūdzu, informējiet par pieprasījuma izskatīšanu.`;
  return (
    <div className={styles.request}>
      <p>{lead}</p>
      <div className="field">
        <span>Pieprasījuma veids</span>
        <Select
          label="Pieprasījuma veids"
          value={kind}
          onValueChange={setKind}
          options={Object.entries(kinds).map(([value, label]) => ({
            value,
            label,
          }))}
        />
      </div>
      <div className="field">
        <label htmlFor={`${id}-reference`}>Lapa vai ieraksts</label>
        <input
          id={`${id}-reference`}
          value={reference}
          onChange={(event) => setReference(event.target.value)}
          placeholder="Uzņēmuma numurs vai saite"
          maxLength={500}
        />
      </div>
      <div className="field">
        <label htmlFor={`${id}-description`}>Kas jāpārbauda?</label>
        <textarea
          id={`${id}-description`}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          placeholder="Apraksti kļūdu un, ja vari, pievieno avota saiti."
          rows={7}
          maxLength={4000}
        />
      </div>
      <p>
        Pieprasījums paliek pārlūkā, līdz to nokopē vai atver savā e-pasta
        lietotnē. Nepievieno personas kodu vai dokumenta kopiju.
      </p>
      <div className={styles.actions}>
        {description.trim() ? (
          <CopyButton label="Kopēt pieprasījumu" value={body} />
        ) : (
          <button type="button" className="button" disabled>
            Kopēt pieprasījumu
          </button>
        )}
        {email && description.trim() && (
          <a
            className="text-action"
            href={`mailto:${email}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`}
          >
            Atvērt e-pastā
          </a>
        )}
        {!email && (
          <span>
            Saziņas adrese šajā izstrādes versijā vēl nav konfigurēta.
          </span>
        )}
      </div>
    </div>
  );
}
