"use client";

import { useEffect, useSyncExternalStore } from "react";
import {
  addRecentCompany,
  parseRecentCompanies,
  recentCompaniesKey,
  recentCompaniesOffKey,
  serializeRecentCompanies,
  type RecentCompany,
} from "@/lib/recent-companies";

export type RecentCompaniesState = {
  /** False when the browser blocks localStorage (some private modes). */
  available: boolean;
  enabled: boolean;
  items: RecentCompany[];
};

const listeners = new Set<() => void>();
const unavailable: RecentCompaniesState = {
  available: false,
  enabled: false,
  items: [],
};
let cache: { raw: string | null; off: boolean; state: RecentCompaniesState } = {
  raw: null,
  off: false,
  state: { available: true, enabled: true, items: [] },
};

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function snapshot(): RecentCompaniesState {
  const store = storage();
  if (!store) return unavailable;
  let raw: string | null, off: boolean;
  try {
    raw = store.getItem(recentCompaniesKey);
    off = store.getItem(recentCompaniesOffKey) === "off";
  } catch {
    return unavailable;
  }
  // Same strings, same object: useSyncExternalStore needs a stable snapshot.
  if (raw !== cache.raw || off !== cache.off)
    cache = {
      raw,
      off,
      state: {
        available: true,
        enabled: !off,
        items: off ? [] : parseRecentCompanies(raw),
      },
    };
  return cache.state;
}

const serverSnapshot = () => null;

function subscribe(listener: () => void) {
  listeners.add(listener);
  // Other tabs: the storage event fires there when this tab writes.
  const external = (event: StorageEvent) => {
    if (
      event.key === null ||
      event.key === recentCompaniesKey ||
      event.key === recentCompaniesOffKey
    )
      listener();
  };
  window.addEventListener("storage", external);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", external);
  };
}

function write(change: (store: Storage) => void) {
  const store = storage();
  if (!store) return;
  try {
    change(store);
  } catch {
    // Quota or privacy settings: the history is a convenience, never an error.
  }
  listeners.forEach((listener) => listener());
}

/** Records a company profile view unless the visitor turned history off. */
export function recordCompanyView(company: { id: string; name: string }) {
  const current = snapshot();
  if (!current.available || !current.enabled) return;
  write((store) =>
    store.setItem(
      recentCompaniesKey,
      serializeRecentCompanies(
        addRecentCompany(current.items, company, Date.now()),
      ),
    ),
  );
}

export function clearRecentCompanies() {
  write((store) => store.removeItem(recentCompaniesKey));
}

/** Turning history off also deletes what was kept. */
export function setRecentCompaniesEnabled(enabled: boolean) {
  write((store) => {
    if (enabled) store.removeItem(recentCompaniesOffKey);
    else {
      store.setItem(recentCompaniesOffKey, "off");
      store.removeItem(recentCompaniesKey);
    }
  });
}

/**
 * The visitor's recent companies, or `null` until the page has hydrated
 * (the server never knows them, so it renders nothing in their place).
 */
export function useRecentCompanies(): RecentCompaniesState | null {
  return useSyncExternalStore(subscribe, snapshot, serverSnapshot);
}

/** Records the view after mount, so it never delays the profile itself. */
export function useRecordCompanyView(id: string, name: string) {
  useEffect(() => recordCompanyView({ id, name }), [id, name]);
}
