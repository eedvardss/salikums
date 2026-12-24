"use client";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { date } from "@shared/lib/format";
import type { FundingDetail } from "@shared/lib/funding";
import ProjectIndicators from "./project-indicators";
import ProjectRecords from "./project-records";
import PublicMoneyTrail from "./public-money-trail";
import { useProjectRecords } from "@shared/components/projects/use-project-records";

/** One EU-funded project: money trail, indicators, payments and contracts. */
export default function FundingProject({
  initial: project,
}: {
  initial: FundingDetail;
}) {
  const records = useProjectRecords(project);
  return (
    <main id="main" className="browse-page funding-detail">
      <Link href="/projects" className="browse-back">
        <ArrowLeft size={15} />
        Projekti
      </Link>
      <p className="funding-detail-kicker">
        {project.program_label}
        {project.status ? ` · ${project.status}` : ""}
      </p>
      <h1>{project.name}</h1>
      <div className="funding-dates">
        <span>{project.number}</span>
        {(project.start || project.end) && (
          <span>
            {date(project.start)}–{date(project.end)}
          </span>
        )}
      </div>
      <PublicMoneyTrail
        key={`money:${project.id}`}
        project={project}
        onSelectRecords={records.switchTab}
      />
      {project.description && (
        <details className="project-description">
          <summary>Par projektu</summary>
          <p>{project.description}</p>
        </details>
      )}
      <ProjectIndicators
        key={`indicators:${project.id}`}
        project={project.id}
      />
      <ProjectRecords project={project} records={records} />
      <details className="browse-method">
        <summary>Datu avoti</summary>
        <p>
          <a href={project.source_url} target="_blank" rel="noreferrer">
            CFLA atvērtie dati ↗
          </a>{" "}
          · EUR
        </p>
        <p>
          {project.updated_at
            ? `Avotā atjaunots: ${date(project.updated_at)}. `
            : ""}
          Vietējā kopija: {date(project.snapshot_at)}.
        </p>
        {project.source_updated_at && !project.updated_at && (
          <p>
            Avotā norādītais atjaunošanas datums (
            {date(project.source_updated_at)}) ir vēlāks par datu kopiju; tas
            nav izmantots aktualitātes noteikšanai.
          </p>
        )}
        <p>
          Saņēmēji, partneri un izpildītāji sasaistīti pēc avota reģistrācijas
          numura. Summas attiecas uz projektu, nevis katru iesaistīto uzņēmumu.
          Līgumu ieraksti netiek summēti ar projekta maksājumiem.
        </p>
      </details>
    </main>
  );
}
