import { notFound } from "next/navigation";
import { personsPublished } from "@/lib/publication";

/** Company-only mode: professional profiles are person pages and do not exist. */
export default function ProfessionalLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  if (!personsPublished()) notFound();
  return children;
}
