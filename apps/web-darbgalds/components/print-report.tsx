"use client";
import { createPortal } from "react-dom";
import { Printer } from "lucide-react";
import {
  PrintReport,
  type PrintReportProps,
} from "@shared/components/print-report/report";
import { usePrinting } from "@shared/components/print-report/use-printing";
import "./print-report.css";

/**
 * "Drukāt / PDF": renders a compact report of the company and opens the
 * browser's print dialog (save as PDF there). The report is mounted only while
 * printing, also for Ctrl+P, and the screen is hidden by `print-report.css`.
 */
export default function PrintReportAction({ ...report }: PrintReportProps) {
  const { mounted, busy, sanctions, print } = usePrinting(report.data);
  return (
    <>
      <button type="button" className="button" onClick={print} disabled={busy}>
        <Printer size={16} aria-hidden="true" />
        Drukāt / PDF
      </button>
      {mounted &&
        createPortal(
          <div className="print-report-root">
            <PrintReport {...report} sanctions={sanctions} />
          </div>,
          document.body,
        )}
    </>
  );
}
