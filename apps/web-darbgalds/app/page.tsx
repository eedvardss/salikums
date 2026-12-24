import { Suspense } from "react";
import Landing from "@/components/landing/landing";
import {
  landingFigures,
  largestCompanies,
} from "@/components/landing/landing-data";

export default async function Home() {
  const [figures, largest] = await Promise.all([
    landingFigures(),
    largestCompanies(20),
  ]);
  return (
    <Suspense>
      <Landing figures={figures} largest={largest} />
    </Suspense>
  );
}
