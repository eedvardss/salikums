"use client";
import { createContext, useContext } from "react";

const PersonsPublished = createContext(true);

/** Tells client components whether person data is published (see lib/publication.ts). */
export function PublicationProvider({
  personsPublished,
  children,
}: {
  personsPublished: boolean;
  children: React.ReactNode;
}) {
  return (
    <PersonsPublished value={personsPublished}>{children}</PersonsPublished>
  );
}

export const usePersonsPublished = () => useContext(PersonsPublished);
