"use client";
import { createPortal } from "react-dom";
import type { ReactNode } from "react";
import { PrintReport, type PrintReportProps } from "./print-report/report";
import { usePrinting } from "./print-report/use-printing";
import "@design/print-report.css";

/**
 * "Drukāt / PDF": renders a compact report of the company and opens the
 * browser's print dialog (save as PDF there). The report is mounted only while
 * printing, also for Ctrl+P, and the screen is hidden by `print-report.css`.
 */
export default function PrintReportAction({
  className,
  title,
  children,
  ...report
}: PrintReportProps & {
  className: string;
  /** Names the button when it shows only an icon. */
  title?: string;
  children: ReactNode;
}) {
  const { mounted, busy, sanctions, print } = usePrinting(report.data);
  return (
    <>
      <button
        type="button"
        className={className}
        onClick={print}
        disabled={busy}
        aria-label={title}
        title={title}
      >
        {children}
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
