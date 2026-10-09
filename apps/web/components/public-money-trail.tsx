"use client";

import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { date, money, number } from "@/lib/format";
import {
  roleLabels,
  unlinkedExplanation,
  unlinkedParticipants,
  type FundingDetail,
} from "@/lib/funding";
import type { MoneyParticipant, MoneyTrail } from "@/lib/public-money";
import ScrollResults from "./scroll-results";
import SourceEntity from "./source-entity";
import styles from "./public-money.module.css";
import { useGrowingList } from "./use-growing-list";

export default function PublicMoneyTrail({
  project,
  onSelectRecords,
}: {
  project: FundingDetail;
  onSelectRecords: (kind: "payments" | "contracts") => void;
}) {
  const { data, loading, error, loadMore, hasMore, capped } = useGrowingList({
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
  const fallbackParticipants = new Map<string, MoneyParticipant>();
  for (const item of project.participants) {
    const existing = fallbackParticipants.get(item.registration_number);
    if (existing) {
      if (!existing.roles.includes(item.role)) existing.roles.push(item.role);
    } else {
      fallbackParticipants.set(item.registration_number, {
        registration_number: item.registration_number,
        name: item.name,
        roles: [item.role],
      });
    }
  }
  const participants = data?.participants.items || [
    ...fallbackParticipants.values(),
  ];
  const sources = data?.sources;
  const unlinked = unlinkedParticipants(project);
  return (
    <section className={styles.trail} aria-labelledby="money-trail-title">
      <div className={styles.heading}>
        <h2 id="money-trail-title">Publiskās naudas taka</h2>
        <a
          href={sources?.project || project.source_url}
          target="_blank"
          rel="noreferrer"
        >
          CFLA <ArrowUpRight size={12} />
        </a>
      </div>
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
            href={sources?.payments || project.source_url}
            target="_blank"
            rel="noreferrer"
          >
            Publicētie projekta maksājumi <ArrowUpRight size={11} />
          </a>
          <strong>{money(project.payments_total, "EUR")}</strong>
          <small>
            {number(project.payment_count)} ieraksti
            {data?.payments.first && data.payments.last
              ? ` · ${date(data.payments.first)}–${date(data.payments.last)}`
              : ""}
          </small>
        </div>
      </div>
      <div className={styles.trailBody}>
        <div className={styles.participants}>
          <h3>
            Iesaistītie uzņēmumi
            {data ? ` · ${number(data.participants.total)}` : ""}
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
            {data && !data.participants.total && (
              <p className={styles.inline}>
                Ar UR uzņēmumu reģistra kopiju sasaistītu uzņēmumu nav.
              </p>
            )}
          </ScrollResults>
          {unlinked && unlinked.total > 0 && (
            <div className={styles.unlinked}>
              <h3 title={unlinkedExplanation}>
                Organizācijas bez UR saites · {number(unlinked.total)}
              </h3>
              <p>
                Iestādes un citas organizācijas ar avotā publicēto reģistrācijas
                numuru un nosaukumu. Pēc nosaukuma tās ar uzņēmumiem netiek
                sasaistītas.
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
                  Vēl {number(unlinked.hidden)} organizācijas pieejamas CFLA
                  datu avotā.
                </p>
              )}
            </div>
          )}
        </div>
        <div className={styles.evidenceLinks}>
          <h3>Projekta avota ieraksti</h3>
          <a
            href="#project-records"
            onClick={() => onSelectRecords("payments")}
          >
            Maksājumi <span>{number(project.payments.total)}</span>
          </a>
          <a
            href="#project-records"
            onClick={() => onSelectRecords("contracts")}
          >
            Līgumu ieraksti <span>{number(project.contracts.total)}</span>
          </a>
          {data?.agreement_signed_on && (
            <p>Finansējuma līgums · {date(data.agreement_signed_on)}</p>
          )}
          <p>
            Maksājumi publicēti projektam; saņemtā summa katram izpildītājam nav
            identificēta.
          </p>
          {unlinked ? (
            <p>
              Uzņēmumi sasaistīti tikai pēc avota reģistrācijas numura.
              Organizācijas bez UR saites parādītas atsevišķi, kā publicētas;
              puses bez reģistrācijas numura un fiziskas personas netiek
              rādītas.
            </p>
          ) : (
            <p>
              Parādīti ar UR ierakstiem sasaistītie uzņēmumi. Iestādes un citas
              avotā norādītās puses bez šādas saites šajā sarakstā nav
              iekļautas.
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
      </div>
      {capped && (
        <p className={styles.inline}>
          Pārējās iesaistītās puses pieejamas CFLA datu avotā.
        </p>
      )}
    </section>
  );
}
