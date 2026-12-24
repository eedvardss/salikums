"use client";

import Select from "@shared/components/select";
import {
  requestKinds,
  useCorrectionRequest,
} from "@shared/components/use-correction-request";
import CopyButton from "@shared/components/copy-button";

export default function CorrectionRequest({
  company = "",
  email,
}: {
  company?: string;
  email?: string;
}) {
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
    <section className="correction-request" aria-labelledby="correction-title">
      <h2 id="correction-title">Sagatavot pieprasījumu</h2>
      <div className="correction-fields">
        <div className="correction-kind">
          <span>Pieprasījuma veids</span>
          <Select
            label="Pieprasījuma veids"
            value={kind}
            onValueChange={setKind}
            options={requestKinds}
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
        {message ? (
          <CopyButton label="Kopēt pieprasījumu" value={message} />
        ) : (
          <button className="button small" disabled>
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
    </section>
  );
}
