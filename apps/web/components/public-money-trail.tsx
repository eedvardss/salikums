"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { date, money, number } from "@/lib/format";
import { fundingRoles, type FundingDetail } from "@/lib/funding";
import type { MoneyParticipant, MoneyTrail } from "@/lib/public-money";
import ScrollResults from "./scroll-results";
import styles from "./public-money.module.css";

export default function PublicMoneyTrail({
  project,
  onSelectRecords,
}: {
  project: FundingDetail;
  onSelectRecords: (kind: "payments" | "contracts") => void;
}) {
  const [data, setData] = useState<MoneyTrail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const request = useRef<AbortController | null>(null);
  const nextOffset = useRef(0);
  useEffect(() => {
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    setData(null);
    nextOffset.current = 0;
    setLoading(true);
    setError("");
    fetch(`/api/v1/funding/${project.id}/trail`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok)
          throw Error("Projekta saistību ierakstus neizdevās ielādēt.");
        return response.json() as Promise<MoneyTrail>;
      })
      .then((result) => {
        if (controller.signal.aborted) return;
        if (!result.participants.items.length && result.participants.total)
          throw Error("Projekta saistību ieraksti nav pieejami.");
        nextOffset.current = result.participants.items.length;
        setData(result);
      })
      .catch((reason) => {
        if (!controller.signal.aborted) setError(reason.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          request.current = null;
          setLoading(false);
        }
      });
    return () => {
      controller.abort();
      request.current?.abort();
    };
  }, [project.id, retry]);
  async function more() {
    if (!data) {
      setRetry((value) => value + 1);
      return;
    }
    const offset = nextOffset.current;
    if (request.current || offset >= data.participants.total || offset > 10000)
      return;
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setError("");
    try {
      const response = await fetch(
        `/api/v1/funding/${project.id}/trail?offset=${offset}`,
        { signal: controller.signal },
      );
      if (!response.ok)
        throw Error("Nākamos saistību ierakstus neizdevās ielādēt.");
      const result: MoneyTrail = await response.json();
      if (controller.signal.aborted) return;
      if (
        !result.participants.items.length &&
        result.participants.total > offset
      )
        throw Error("Nākamie saistību ieraksti nav pieejami.");
      nextOffset.current = offset + result.participants.items.length;
      setData((previous) =>
        previous
          ? {
              ...previous,
              participants: {
                ...result.participants,
                items: [
                  ...previous.participants.items,
                  ...result.participants.items.filter(
                    (item) =>
                      !previous.participants.items.some(
                        (existing) =>
                          existing.registration_number ===
                          item.registration_number,
                      ),
                  ),
                ],
              },
            }
          : result,
      );
    } catch (reason) {
      if (!controller.signal.aborted)
        setError(
          reason instanceof Error
            ? reason.message
            : "Neizdevās ielādēt ierakstus.",
        );
    } finally {
      if (request.current === controller) {
        request.current = null;
        setLoading(false);
      }
    }
  }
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
            hasMore={
              !!data &&
              nextOffset.current < data.participants.total &&
              nextOffset.current <= 10000
            }
            loading={loading}
            error={error}
            onLoadMore={more}
            resetKey={project.id}
            className={styles.participantScroll}
          >
            <ul>
              {participants.map((item) => (
                <li key={item.registration_number}>
                  <Link href={`/company/${item.registration_number}`}>
                    {item.name} <ArrowUpRight size={12} />
                  </Link>
                  <span>
                    {item.roles
                      .map((role) => fundingRoles[role] || role)
                      .join(" · ")}
                  </span>
                </li>
              ))}
            </ul>
          </ScrollResults>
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
          <p>
            Parādīti ar UR ierakstiem sasaistītie uzņēmumi. Iestādes un citas
            avotā norādītās puses bez šādas saites šajā sarakstā nav iekļautas.
          </p>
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
      {data &&
        nextOffset.current > 10000 &&
        nextOffset.current < data.participants.total && (
          <p className={styles.inline}>
            Pārējās iesaistītās puses pieejamas CFLA datu avotā.
          </p>
        )}
    </section>
  );
}
