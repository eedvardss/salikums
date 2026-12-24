"use client";

import { useId } from "react";
import Select from "@shared/components/select";
import {
  requestKinds,
  useCorrectionRequest,
} from "@shared/components/use-correction-request";
import CopyButton from "@shared/components/copy-button";
import styles from "./correction-request.module.css";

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
  const {
    kind,
    setKind,
    reference,
    setReference,
    description,
    setDescription,
    message,
    mailto,
  } = useCorrectionRequest(company, email);
  return (
    <div className={styles.request}>
      <p>{lead}</p>
      <div className="field">
        <span>Pieprasījuma veids</span>
        <Select
          label="Pieprasījuma veids"
          value={kind}
          onValueChange={setKind}
          options={requestKinds}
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
        {message ? (
          <CopyButton label="Kopēt pieprasījumu" value={message} />
        ) : (
          <button type="button" className="button" disabled>
            Kopēt pieprasījumu
          </button>
        )}
        {mailto && (
          <a className="text-action" href={mailto}>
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
