"use client";
import { useState } from "react";
import { Building2 } from "lucide-react";
import type { WebPresence } from "@shared/lib/types";
import styles from "./company-icon.module.css";

/** The company's site icon in a list, or a building when there is none. */
export default function CompanyIcon({
  presence,
}: {
  presence?: WebPresence | null;
}) {
  const [failed, setFailed] = useState<string | null>(null);
  const icon = presence?.icon_url;
  return (
    <span className={styles.icon} aria-hidden="true">
      {icon && failed !== icon ? (
        <img
          src={icon}
          width={24}
          height={24}
          alt=""
          loading="lazy"
          onError={() => setFailed(icon)}
        />
      ) : (
        <Building2 size={21} strokeWidth={1.5} />
      )}
    </span>
  );
}
