"use client";

import { useSyncExternalStore } from "react";
import {
  parseSavedLists,
  savedListsKey,
  serializeSavedLists,
  type ListChange,
  type SavedList,
} from "@/lib/saved-lists";

export type SavedListsState = {
  /** False when the browser blocks localStorage (some private modes). */
  available: boolean;
  lists: SavedList[];
};

const listeners = new Set<() => void>();
const unavailable: SavedListsState = { available: false, lists: [] };
let cache: { raw: string | null; state: SavedListsState } = {
  raw: null,
  state: { available: true, lists: [] },
};

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function snapshot(): SavedListsState {
  const store = storage();
  if (!store) return unavailable;
  let raw: string | null;
  try {
    raw = store.getItem(savedListsKey);
  } catch {
    return unavailable;
  }
  // Same string, same object: useSyncExternalStore needs a stable snapshot.
  if (raw !== cache.raw)
    cache = { raw, state: { available: true, lists: parseSavedLists(raw) } };
  return cache.state;
}

const serverSnapshot = () => null;

function subscribe(listener: () => void) {
  listeners.add(listener);
  // Other tabs: the storage event fires there when this tab writes.
  const external = (event: StorageEvent) => {
    if (event.key === null || event.key === savedListsKey) listener();
  };
  window.addEventListener("storage", external);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", external);
  };
}

export type SaveResult = ListChange | { ok: false; reason: "unavailable" };

/**
 * Applies a change to the freshest stored lists (another tab may have written
 * since this one rendered) and stores the result.
 */
export function changeSavedLists(
  change: (lists: SavedList[]) => ListChange,
): SaveResult {
  const current = snapshot();
  const store = storage();
  if (!current.available || !store) return { ok: false, reason: "unavailable" };
  const result = change(current.lists);
  if (!result.ok) return result;
  try {
    if (result.lists.length)
      store.setItem(savedListsKey, serializeSavedLists(result.lists));
    else store.removeItem(savedListsKey);
  } catch {
    // Quota or privacy settings: report it instead of pretending it was saved.
    listeners.forEach((listener) => listener());
    return { ok: false, reason: "unavailable" };
  }
  listeners.forEach((listener) => listener());
  return result;
}

export function clearSavedLists() {
  const store = storage();
  if (!store) return;
  try {
    store.removeItem(savedListsKey);
  } catch {
    // Nothing more to do: the browser refused access.
  }
  listeners.forEach((listener) => listener());
}

/**
 * The visitor's saved lists, or `null` until the page has hydrated (the
 * server never knows them, so it renders nothing in their place).
 */
export function useSavedLists(): SavedListsState | null {
  return useSyncExternalStore(subscribe, snapshot, serverSnapshot);
}

export const unavailableMessage =
  "Šis pārlūks neļauj vietnei izmantot localStorage (vai tajā vairs nav vietas), tāpēc sarakstus nevar saglabāt.";
