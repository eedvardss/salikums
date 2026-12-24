"use client";
import { useState } from "react";
import { Building2, Globe, Phone } from "lucide-react";
import type { WebPresence } from "@shared/lib/types";
import styles from "./company-web.module.css";

export function CompanyIcon({ presence }: { presence?: WebPresence | null }) {
  const [failed, setFailed] = useState<string | null>(null);
  const icon = presence?.icon_url;
  return (
    <span className={styles.icon} aria-hidden="true">
      {icon && failed !== icon ? (
        <img
          src={icon}
          width={24}
          height={24}
          alt=""
          loading="lazy"
          onError={() => setFailed(icon)}
        />
      ) : (
        <Building2 size={21} strokeWidth={1.5} />
      )}
    </span>
  );
}

/** The company's own site icon beside its name; nothing when there is none or it fails to load. */
export function CompanyLogo({
  url,
  className = styles.logo,
}: {
  url?: string | null;
  className?: string;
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

export function CompanyContacts({
  presence,
  className = styles.contacts,
}: {
  presence?: WebPresence | null;
  className?: string;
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
