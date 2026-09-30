import type { Metadata } from "next";
import type { Profile } from "@/lib/types";
import CompanyComparison from "@/components/company-comparison";
export const metadata: Metadata = {
  title: "Uzņēmumu salīdzinājums",
  robots: { index: false, follow: true },
};
async function load(id: string | undefined) {
  if (!id) return { data: null, error: "" };
  if (!/^\d{11}$/.test(id))
    return { data: null, error: "Pārbaudi uzņēmuma reģistrācijas numuru." };
  try {
    const response = await fetch(
      `${process.env.API_URL || "http://127.0.0.1:8100"}/api/v1/companies/${id}`,
      { cache: "no-store" },
    );
    if (response.status === 404)
      return { data: null, error: "Uzņēmums nav atrasts. Izvēlies citu." };
    if (!response.ok) throw new Error();
    return { data: (await response.json()) as Profile, error: "" };
  } catch {
    return {
      data: null,
      error: "Neizdevās ielādēt uzņēmumu. Mēģini vēlreiz vai izvēlies citu.",
    };
  }
}
export default async function ComparePage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const left = typeof params.left === "string" ? params.left : undefined;
  const right = typeof params.right === "string" ? params.right : undefined;
  const [a, b] = await Promise.all([
    load(left),
    load(right === left ? undefined : right),
  ]);
  return (
    <CompanyComparison
      key={`${left}:${right}`}
      left={a.data}
      right={b.data}
      errors={[
        a.error,
        right && right === left ? "Izvēlies divus dažādus uzņēmumus." : b.error,
      ]}
    />
  );
}
