"use client";
import { useState } from "react";
import { Globe, Phone } from "lucide-react";
import type { WebPresence } from "../lib/types";

/** The company's own site icon beside its name; nothing when there is none or it fails to load. */
export function CompanyLogo({
  url,
  className,
}: {
  url?: string | null;
  className: string;
}) {
  const [failed, setFailed] = useState<string | null>(null);
  if (!url || failed === url) return null;
  return (
    <img
      className={className}
      src={url}
      width={44}
      height={44}
      alt=""
      onError={() => setFailed(url)}
    />
  );
}

/** The website and phone numbers found on the company's own site. */
export function CompanyContacts({
  presence,
  className,
}: {
  presence?: WebPresence | null;
  className: string;
}) {
  if (!presence?.website && !presence?.phones?.length) return null;
  const checked = presence.checked_at
    ? new Date(presence.checked_at).toLocaleDateString("lv-LV")
    : null;
  const source = checked
    ? `Uzņēmuma vietnē pārbaudīts ${checked}`
    : "Avots: uzņēmuma vietne";
  return (
    <div className={className} aria-label="Uzņēmuma kontakti">
      {presence.website && (
        <a
          href={presence.website}
          target="_blank"
          rel="noopener noreferrer"
          title={source}
        >
          <Globe size={16} aria-hidden="true" />
          <span>
            {new URL(presence.website).hostname.replace(/^www\./, "")}
          </span>
        </a>
      )}
      {presence.phones.map((phone) => (
        <a key={phone.number} href={`tel:${phone.number}`} title={source}>
          <Phone size={16} aria-hidden="true" />
          <span>
            {phone.number.replace(/^(\+371)(\d{4})(\d{4})$/, "$1 $2 $3")}
          </span>
        </a>
      ))}
    </div>
  );
}
