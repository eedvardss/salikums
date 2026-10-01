import { useSearchParams } from "next/navigation";
import type { LandingDesignProps } from "./types";
import styles from "./focus.module.css";

const introductions: Record<string, [string, string]> = {
  companies: ["Atrodi uzņēmumu.", "Finanses, cilvēki un saistības vienuviet."],
  people: [
    "Atrodi cilvēku.",
    "Publiski reģistrētās lomas un saistītie uzņēmumi.",
  ],
  projects: ["Atrodi projektu.", "Finansējums, dalībnieki un projekta norise."],
  procurement: [
    "Atrodi līgumu.",
    "Publiskie iepirkumi, pasūtītāji un piegādātāji.",
  ],
  addresses: ["Atrodi adresi.", "Vieta kartē un tajā reģistrētie uzņēmumi."],
  industries: ["Atrodi nozari.", "Uzņēmumi un to darbības jomas."],
};

/** Revision 2: one composed search surface; the map has its own useful screen. */
export default function Focus({ header, search, footer }: LandingDesignProps) {
  const params = useSearchParams();
  const [title, description] =
    introductions[params.get("kind") || "companies"] || introductions.companies;
  return (
    <div className={styles.page}>
      <div className={styles.surface}>
        {header}
        <main className={styles.main} id="main">
          <div className={styles.intro}>
            <h1 className={styles.title}>{title}</h1>
            <p className={styles.description}>{description}</p>
          </div>
          <div className={styles.search}>{search}</div>
        </main>
        <div className={styles.footer}>{footer}</div>
      </div>
    </div>
  );
}
