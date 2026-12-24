"use client";
import { usePathname } from "next/navigation";
import type { MouseEvent, ReactNode } from "react";
import { otherDesignAddress } from "../lib/other-design";

/** Opens the current page in the other design; nothing while its address is not configured. */
export default function OtherDesignLink({ children }: { children: ReactNode }) {
  const site = process.env.OTHER_DESIGN_URL;
  const pathname = usePathname();
  if (!site) return null;
  // Filters and the map view change the address without a render, so read it at the last moment.
  const followAddress = (event: MouseEvent<HTMLAnchorElement>) => {
    event.currentTarget.href = otherDesignAddress(site, window.location);
  };
  return (
    <a
      href={otherDesignAddress(site, { pathname })}
      title="Šī pati lapa otrā dizainā"
      onPointerDown={followAddress}
      onClick={followAddress}
    >
      {children}
    </a>
  );
}
