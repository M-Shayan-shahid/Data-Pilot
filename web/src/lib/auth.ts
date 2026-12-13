import type { AuthUser } from "./types";

const TOKEN_KEY = "data-pilot.token";
const USER_KEY = "data-pilot.user";

function storageArea(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null; // private mode / storage disabled
  }
}

export function getToken(): string | null {
  return storageArea()?.getItem(TOKEN_KEY) ?? null;
}

export function getCachedUser(): AuthUser | null {
  const raw = storageArea()?.getItem(USER_KEY);
  if (!raw) return null;
  try {
    const user = JSON.parse(raw) as AuthUser;
    return typeof user?.id === "number" && typeof user?.email === "string" ? user : null;
  } catch {
    return null;
  }
}

export function saveSession(token: string, user: AuthUser) {
  const area = storageArea();
  if (!area) return;
  area.setItem(TOKEN_KEY, token);
  area.setItem(USER_KEY, JSON.stringify(user));
  window.dispatchEvent(new Event("dp:session"));
}

export function clearSession() {
  const area = storageArea();
  if (!area) return;
  area.removeItem(TOKEN_KEY);
  area.removeItem(USER_KEY);
}
