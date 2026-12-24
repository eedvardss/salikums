"use client";

import { useState } from "react";
import Select from "@shared/components/select";
import CopyButton from "@shared/components/copy-button";

export default function CorrectionRequest({
  company = "",
  email,
}: {
  company?: string;
  email?: string;
}) {
  const [kind, setKind] = useState("data");
  const [reference, setReference] = useState(
    company ? `/company/${company}` : "",
  );
  const [description, setDescription] = useState("");
  const labels: Record<string, string> = {
    data: "Datu kļūda",
    identity: "Kļūdains personu sasaistījums",
    privacy: "Personas datu tiesību pieprasījums",
  };
  const subject = `Salikums: ${labels[kind]}`;
  const body = `${subject}\nLapa vai ieraksts: ${reference.trim() || "Nav norādīts"}\n\n${description.trim()}\n\nLūdzu, informējiet par pieprasījuma izskatīšanu.`;
  return (
    <section className="correction-request" aria-labelledby="correction-title">
      <h2 id="correction-title">Sagatavot pieprasījumu</h2>
      <div className="correction-fields">
        <div className="correction-kind">
          <span>Pieprasījuma veids</span>
          <Select
            label="Pieprasījuma veids"
            value={kind}
            onValueChange={setKind}
            options={Object.entries(labels).map(([value, label]) => ({
              value,
              label,
            }))}
          />
        </div>
        <label>
          Lapa vai ieraksts
          <input
            value={reference}
            onChange={(event) => setReference(event.target.value)}
            placeholder="Uzņēmuma numurs vai saite"
            maxLength={500}
          />
        </label>
        <label className="correction-description">
          Ko nepieciešams pārbaudīt?
          <textarea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Norādiet kļūdu un, ja pieejams, avota saiti."
            rows={4}
            maxLength={4000}
          />
        </label>
      </div>
      <p>
        Pieprasījums paliek pārlūkā, līdz jūs to nokopējat vai atverat savā
        e-pasta lietotnē. Nepievienojiet personas kodu vai dokumenta kopiju.
      </p>
      <div className="correction-actions">
        {description.trim() ? (
          <CopyButton label="Kopēt pieprasījumu" value={body} />
        ) : (
          <button className="button small" disabled>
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
    </section>
  );
}
