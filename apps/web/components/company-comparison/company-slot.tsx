import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowUpRight } from "lucide-react";
import type { Profile } from "@shared/lib/types";
import { statusLabel } from "@shared/lib/format";
import { companyInsightName } from "@shared/lib/financial-insights";
import { CompanyPicker } from "./company-picker";

/** One side of the comparison: the chosen company, or the picker to choose one. */
export function CompanySlot({
  profile,
  exclude,
  onChoose,
  index,
  error,
  pending,
}: {
  profile: Profile | null;
  exclude?: string;
  onChoose: (id: string) => void;
  index: number;
  error: string;
  pending: boolean;
}) {
  const [editing, setEditing] = useState(!profile);
  const router = useRouter();
  return (
    <section
      className={`compare-slot company-color-${index}`}
      aria-label={`${index}. uzņēmums`}
      aria-busy={pending}
    >
      {profile && editing && (
        <div className="compare-slot-top">
          <button
            type="button"
            className="text-button"
            onClick={() => setEditing(false)}
          >
            Atcelt
          </button>
        </div>
      )}
      {error && (
        <p className="compare-note" role="alert">
          {error}{" "}
          <button className="text-button" onClick={() => router.refresh()}>
            Atkārtot
          </button>
        </p>
      )}
      {editing ? (
        <CompanyPicker
          exclude={exclude}
          onChoose={(id) => {
            if (profile) setEditing(false);
            onChoose(id);
          }}
          label={index === 1 ? "Pirmais uzņēmums" : "Otrais uzņēmums"}
          autoFocus={!!profile}
        />
      ) : (
        profile && (
          <>
            <Link
              className="compare-company-name"
              title={profile.company.name}
              href={`/company/${profile.company.registration_number}`}
            >
              {companyInsightName(profile.company)}
              <ArrowUpRight size={16} />
            </Link>
            <div className="compare-company-meta">
              <span>{profile.company.registration_number}</span>
              <span
                className={`status ${profile.company.status === "active" ? "active" : "inactive"}`}
              >
                <i />
                {statusLabel(profile.company.status)}
              </span>
              <button
                type="button"
                className="text-button compare-change"
                onClick={() => setEditing(true)}
              >
                Mainīt
              </button>
            </div>
          </>
        )
      )}
    </section>
  );
}
