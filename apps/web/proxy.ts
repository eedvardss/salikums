import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import symbols from "@/lib/location-symbols.json";

/** Coats of arms cleared for public use; the rest stay development-only. */
const publicSymbols = new Set(
  Object.values(symbols.places)
    .filter((place) => place.public_use)
    .map((place) => place.symbol),
);

export function proxy(request: NextRequest) {
  if (
    process.env.NODE_ENV !== "development" &&
    !publicSymbols.has(request.nextUrl.pathname)
  ) {
    return new NextResponse(null, { status: 404 });
  }
}

export const config = { matcher: "/location-symbols/:path*" };
