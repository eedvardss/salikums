import { notFound } from "next/navigation";
import { personsPublished } from "@shared/lib/publication";

/** Company-only mode: person pages do not exist (a layout answers before streaming starts). */
export default function PersonLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  if (!personsPublished()) notFound();
  return children;
}
