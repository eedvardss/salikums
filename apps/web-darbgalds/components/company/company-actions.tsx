"use client";
import { useRef, useState } from "react";
import Link from "next/link";
import { Printer } from "lucide-react";
import { FactsDialog } from "@shared/components/company-profile/facts-dialog";
import PrintReportAction from "@shared/components/print-report";
import styles from "./company-heading.module.css";
import type { Overview } from "./use-overview";

/** Register details, print and comparison. */
export default function CompanyActions({ overview }: { overview: Overview }) {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLElement | null>(null);
  const { id, facts, data, series, selected } = overview;
  return (
    <div className={styles.actions}>
      <button
        type="button"
        className="button"
        onClick={(event) => {
          opener.current = event.currentTarget;
          setOpen(true);
        }}
      >
        Rekvizīti
      </button>
      <PrintReportAction
        data={data}
        facts={facts}
        series={series}
        selected={selected}
        className="button"
      >
        <Printer size={16} aria-hidden="true" />
        Drukāt / PDF
      </PrintReportAction>
      <Link className="button primary" href={`/compare?left=${id}`}>
        Salīdzināt
      </Link>
      <FactsDialog
        open={open}
        opener={opener}
        onDismiss={() => setOpen(false)}
        facts={facts}
        company={id}
      />
    </div>
  );
}
