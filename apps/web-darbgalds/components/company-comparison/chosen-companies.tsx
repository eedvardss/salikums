"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { Profile } from "@shared/lib/types";
import { statusLabel } from "@shared/lib/format";
import { companyInsightName } from "@shared/lib/financial-insights";
import { RailGroup } from "../workbench/rail";
import CompanyMark from "./company-mark";
import styles from "./chosen-companies.module.css";

/** Both sides of the comparison: the company and a way to change it. */
export function ChosenCompanies({
  profiles,
  errors,
  choosing,
  pending,
  onChoose,
  onSwap,
}: {
  profiles: (Profile | null)[];
  errors: [string, string];
  /** The side being chosen now. */
  choosing: 0 | 1 | null;
  pending: boolean;
  onChoose: (side: 0 | 1) => void;
  onSwap: () => void;
}) {
  const router = useRouter();
  return (
    <RailGroup title="Salīdzina">
      {([0, 1] as const).map((side) => (
        <div
          key={side}
          className={styles.side}
          data-choosing={choosing === side || undefined}
        >
          <CompanyMark side={side} />
          <Side
            profile={profiles[side]}
            choosing={choosing === side}
            label={side === 0 ? "Pirmais uzņēmums" : "Otrais uzņēmums"}
            onChoose={() => onChoose(side)}
          />
          {errors[side] && (
            <p role="alert">
              {errors[side]}{" "}
              <button type="button" onClick={() => router.refresh()}>
                Atkārtot
              </button>
            </p>
          )}
        </div>
      ))}
      {profiles[0] && profiles[1] && (
        <button
          type="button"
          className={styles.swap}
          disabled={pending}
          onClick={onSwap}
        >
          Samainīt vietām
        </button>
      )}
    </RailGroup>
  );
}

function Side({
  profile,
  choosing,
  label,
  onChoose,
}: {
  profile: Profile | null;
  choosing: boolean;
  label: string;
  onChoose: () => void;
}) {
  if (!profile)
    return (
      <button type="button" className={styles.empty} onClick={onChoose}>
        {choosing ? label : `Izvēlēties: ${label.toLowerCase()}`}
      </button>
    );
  const { company } = profile;
  return (
    <div>
      <Link
        href={`/company/${company.registration_number}`}
        title={company.name}
      >
        {companyInsightName(company)}
      </Link>
      <small>
        {company.registration_number} · {statusLabel(company.status)}
      </small>
      <button type="button" aria-label={`Mainīt: ${label}`} onClick={onChoose}>
        Mainīt
      </button>
    </div>
  );
}
