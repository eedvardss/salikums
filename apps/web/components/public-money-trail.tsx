"use client";

import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { date, money, number } from "@shared/lib/format";
import {
  roleLabels,
  unlinkedExplanation,
  unlinkedParticipants,
  type FundingDetail,
} from "@shared/lib/funding";
import { companiesWithRoles, type MoneyTrail } from "@shared/lib/public-money";
import ScrollResults from "./scroll-results";
import SourceEntity from "@shared/components/source-entity";
import styles from "./public-money.module.css";
import { useGrowingList } from "@shared/components/use-growing-list";

/** Who takes part in a project and which money is published about it. */
export default function PublicMoneyTrail({
  project,
  onSelectRecords,
}: {
  project: FundingDetail;
  onSelectRecords: (kind: "payments" | "contracts") => void;
}) {
  const {
    data: trail,
    loading,
    error,
    loadMore,
    hasMore,
    capped,
  } = useGrowingList({
    url: `/api/v1/funding/${project.id}/trail`,
    listOf: (trail: MoneyTrail) => trail.participants,
    withList: (trail, participants) => ({ ...trail, participants }),
    itemKey: "registration_number",
    messages: {
      load: "Projekta saistību ierakstus neizdevās ielādēt.",
      loadEmpty: "Projekta saistību ieraksti nav pieejami.",
      loadMore: "Nākamos saistību ierakstus neizdevās ielādēt.",
      loadMoreEmpty: "Nākamie saistību ieraksti nav pieejami.",
    },
  });
  // The project page already names its participants while the trail loads.
  const participants =
    trail?.participants.items || companiesWithRoles(project.participants);
  const unlinked = unlinkedParticipants(project);
  return (
    <section className={styles.trail} aria-labelledby="money-trail-title">
      <div className={styles.heading}>
        <h2 id="money-trail-title">Publiskās naudas taka</h2>
        <a
          href={trail?.sources.project || project.source_url}
          target="_blank"
          rel="noreferrer"
        >
          CFLA <ArrowUpRight size={12} />
        </a>
      </div>
      <ProjectAmounts project={project} trail={trail} />
      <div className={styles.trailBody}>
        <div className={styles.participants}>
          <h3>
            Iesaistītie uzņēmumi
            {trail ? ` · ${number(trail.participants.total)}` : ""}
          </h3>
          <ScrollResults
            label="Projekta saņēmējs, partneri un izpildītāji"
            hasMore={hasMore}
            loading={loading}
            error={error}
            onLoadMore={loadMore}
            resetKey={project.id}
            className={styles.participantScroll}
          >
            <ul>
              {participants.map((item) => (
                <li key={item.registration_number}>
                  <Link href={`/company/${item.registration_number}`}>
                    {item.name} <ArrowUpRight size={12} />
                  </Link>
                  <span>{roleLabels(item.roles)}</span>
                </li>
              ))}
            </ul>
            {trail && !trail.participants.total && (
              <p className={styles.inline}>
                Ar UR uzņēmumu reģistra kopiju sasaistītu uzņēmumu nav.
              </p>
            )}
          </ScrollResults>
          {unlinked && unlinked.total > 0 && (
            <UnlinkedOrganisations unlinked={unlinked} />
          )}
        </div>
        <ProjectEvidence
          project={project}
          trail={trail}
          showsUnlinked={!!unlinked}
          onSelectRecords={onSelectRecords}
        />
      </div>
      {capped && (
        <p className={styles.inline}>
          Pārējās iesaistītās puses pieejamas CFLA datu avotā.
        </p>
      )}
    </section>
  );
}

function ProjectAmounts({
  project,
  trail,
}: {
  project: FundingDetail;
  trail: MoneyTrail | null;
}) {
  return (
    <div className={styles.amounts}>
      <div>
        <span>Projekta budžets</span>
        <strong>{money(project.total_cost, "EUR")}</strong>
      </div>
      <div>
        <span>ES līdzfinansējums</span>
        <strong>{money(project.eu_funding, "EUR")}</strong>
      </div>
      <div>
        <a
          href={trail?.sources.payments || project.source_url}
          target="_blank"
          rel="noreferrer"
        >
          Publicētie projekta maksājumi <ArrowUpRight size={11} />
        </a>
        <strong>{money(project.payments_total, "EUR")}</strong>
        <small>
          {number(project.payment_count)} ieraksti
          {trail?.payments.first && trail.payments.last
            ? ` · ${date(trail.payments.first)}–${date(trail.payments.last)}`
            : ""}
        </small>
      </div>
    </div>
  );
}

/** Institutions and others the company register copy does not contain. */
function UnlinkedOrganisations({
  unlinked,
}: {
  unlinked: NonNullable<ReturnType<typeof unlinkedParticipants>>;
}) {
  return (
    <div className={styles.unlinked}>
      <h3 title={unlinkedExplanation}>
        Organizācijas bez UR saites · {number(unlinked.total)}
      </h3>
      <p>
        Iestādes un citas organizācijas ar avotā publicēto reģistrācijas numuru
        un nosaukumu. Pēc nosaukuma tās ar uzņēmumiem netiek sasaistītas.
      </p>
      <div
        className={styles.unlinkedScroll}
        role="region"
        aria-label="Organizācijas bez UR saites"
        tabIndex={0}
      >
        <ul>
          {unlinked.items.map((item) => (
            <li key={`${item.identifier}:${item.name ?? ""}`}>
              <SourceEntity entity={item} />
              <span>{roleLabels(item.roles)}</span>
            </li>
          ))}
        </ul>
      </div>
      {unlinked.hidden > 0 && (
        <p>
          Vēl {number(unlinked.hidden)} organizācijas pieejamas CFLA datu avotā.
        </p>
      )}
    </div>
  );
}

/** Links to the source records, and what they do not say. */
function ProjectEvidence({
  project,
  trail,
  showsUnlinked,
  onSelectRecords,
}: {
  project: FundingDetail;
  trail: MoneyTrail | null;
  /** The source's organisations without a register link are listed too. */
  showsUnlinked: boolean;
  onSelectRecords: (kind: "payments" | "contracts") => void;
}) {
  const sources = trail?.sources;
  return (
    <div className={styles.evidenceLinks}>
      <h3>Projekta avota ieraksti</h3>
      <a href="#project-records" onClick={() => onSelectRecords("payments")}>
        Maksājumi <span>{number(project.payments.total)}</span>
      </a>
      <a href="#project-records" onClick={() => onSelectRecords("contracts")}>
        Līgumu ieraksti <span>{number(project.contracts.total)}</span>
      </a>
      {trail?.agreement_signed_on && (
        <p>Finansējuma līgums · {date(trail.agreement_signed_on)}</p>
      )}
      <p>
        Maksājumi publicēti projektam; saņemtā summa katram izpildītājam nav
        identificēta.
      </p>
      {showsUnlinked ? (
        <p>
          Uzņēmumi sasaistīti tikai pēc avota reģistrācijas numura.
          Organizācijas bez UR saites parādītas atsevišķi, kā publicētas; puses
          bez reģistrācijas numura un fiziskas personas netiek rādītas.
        </p>
      ) : (
        <p>
          Parādīti ar UR ierakstiem sasaistītie uzņēmumi. Iestādes un citas
          avotā norādītās puses bez šādas saites šajā sarakstā nav iekļautas.
        </p>
      )}
      {sources && (
        <p>
          <a href={sources.contracts} target="_blank" rel="noreferrer">
            Līgumu avots ↗
          </a>{" "}
          ·{" "}
          <a href={sources.payments} target="_blank" rel="noreferrer">
            Maksājumu avots ↗
          </a>
        </p>
      )}
    </div>
  );
}
