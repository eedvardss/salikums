"use client";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowDown, ChevronDown, MapPin } from "lucide-react";
import type { Profile } from "@/lib/types";
import { statusLabel } from "@/lib/format";
import { splitCompanyTitle } from "@/lib/company-title";
import CopyButton from "@/components/copy-button";
import { CompanyContacts, CompanyLogo } from "./company-web";
import styles from "./company-hero.module.css";

const plainClick = (event: React.MouseEvent) =>
  !(event.metaKey || event.ctrlKey || event.shiftKey || event.altKey);

/** "Salīdzināt" with its second target (the industry) behind a small menu. */
function CompareButton({
  id,
  onIndustry,
}: {
  id: string;
  onIndustry?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (event: Event) => {
      if (
        event instanceof KeyboardEvent
          ? event.key === "Escape"
          : !root.current?.contains(event.target as Node)
      )
        setOpen(false);
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  if (!onIndustry)
    return (
      <a className={styles.primary} href={`/compare?left=${id}`}>
        Salīdzināt
      </a>
    );
  return (
    <div className={styles.split} ref={root}>
      <a href={`/compare?left=${id}`}>Salīdzināt</a>
      <button
        type="button"
        aria-expanded={open}
        aria-controls="compare-options"
        aria-label="Salīdzināšanas iespējas"
        onClick={() => setOpen(!open)}
      >
        <ChevronDown size={16} aria-hidden="true" />
      </button>
      {open && (
        <ul id="compare-options" className={styles.menu}>
          <li>
            <a href={`/compare?left=${id}`}>
              Ar citu uzņēmumu
              <small>Divi uzņēmumi blakus</small>
            </a>
          </li>
          <li>
            <a
              href="?section=competitors#details"
              onClick={(event) => {
                if (!plainClick(event)) return;
                event.preventDefault();
                setOpen(false);
                onIndustry();
              }}
            >
              Ar nozari
              <small>Konkurenti un nozares rādītāji</small>
            </a>
          </li>
        </ul>
      )}
    </div>
  );
}

/**
 * Company masthead: logo beside the name, two quiet fact lines under it
 * (register facts; where and how to reach it), actions on the right.
 * The previous centred header is kept at git tag header-centered-2026-10-10.
 */
export default function CompanyHero({
  data,
  name,
  onFacts,
  onTopic,
  print,
  industryCompare,
  links,
}: {
  data: Profile;
  name: string;
  onFacts: (opener: HTMLButtonElement) => void;
  onTopic: (key: string, reveal?: boolean) => void;
  print: ReactNode;
  industryCompare: boolean;
  links: string[][];
}) {
  const { company, vat } = data;
  const id = company.registration_number;
  const { form } = splitCompanyTitle(company.name);
  const industry = company.industry
    ? company.industry_label
      ? `${company.industry_label} · NACE ${company.industry}`
      : `NACE ${company.industry}`
    : null;
  return (
    <header className={styles.hero}>
      <CompanyLogo url={data.web_presence?.icon_url} className={styles.logo} />
      <h1 className={styles.name}>
        {name}
        {form && name !== company.name && (
          <span className={styles.form}>{form}</span>
        )}
      </h1>
      <div className={styles.facts}>
        <p className={styles.register}>
          <span
            className={`centrs-company-status${company.status === "active" ? " active-status" : ""}`}
          >
            {statusLabel(company.status)}
          </span>
          {vat && (
            <span>
              {vat.active ? "PVN maksātājs" : "Izslēgts no PVN reģistra"}
            </span>
          )}
          <span className={styles.id}>
            {id}
            <CopyButton value={id} label="Kopēt reģistrācijas numuru" compact />
          </span>
          {industry && (
            <span
              title={
                company.industry_classification
                  ? `Nosaukums no CSP ${company.industry_classification} vārdnīcas; VID kodam redakciju nenorāda`
                  : undefined
              }
            >
              {industry}
            </span>
          )}
        </p>
        <div className={styles.reach}>
          {company.address && (
            <a
              href="?section=address#details"
              onClick={() => onTopic("address")}
            >
              <MapPin size={16} aria-hidden="true" />
              <span>{company.address}</span>
            </a>
          )}
          <CompanyContacts
            presence={data.web_presence}
            className={styles.contents}
          />
        </div>
        {links.length > 0 && (
          <nav className={styles.links} aria-label="Izpētīt uzņēmumu">
            {links.map(([key, label]) => (
              <a
                key={key}
                href={`?section=${key}#details`}
                onClick={(event) => {
                  if (!plainClick(event)) return;
                  event.preventDefault();
                  onTopic(key, true);
                }}
              >
                {label} <ArrowDown size={13} aria-hidden="true" />
              </a>
            ))}
          </nav>
        )}
      </div>
      <div className={styles.actions}>
        <button
          className={styles.button}
          onClick={(event) => onFacts(event.currentTarget)}
        >
          Rekvizīti
        </button>
        {print}
        <CompareButton
          id={id}
          onIndustry={
            industryCompare ? () => onTopic("competitors", true) : undefined
          }
        />
      </div>
    </header>
  );
}

export { styles as heroStyles };
