import type { ReactNode } from "react";
import { notFound } from "next/navigation";
import { personsPublished } from "../lib/publication";

/** Company-only mode: pages about people do not exist (a layout answers before streaming starts). */
export default function PersonsPublishedLayout({
  children,
}: {
  children: ReactNode;
}) {
  if (!personsPublished()) notFound();
  return children;
}
