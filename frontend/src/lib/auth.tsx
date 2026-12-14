import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api, tokenStore } from "./api";

export type Me = {
  id: number; email: string; name: string; role: string; role_name: string; permissions: string[]; mfa_enabled: boolean;
};

type Ctx = { me: Me | null; loading: boolean; login: (e: string, p: string) => Promise<void>; logout: () => void; can: (p: string) => boolean };
const AuthCtx = createContext<Ctx>(null as unknown as Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    if (!tokenStore.get()) { setLoading(false); return; }
    api.get<Me>("/auth/me").then(setMe).catch(() => tokenStore.clear()).finally(() => setLoading(false));
  }, []);
  const login = async (email: string, password: string) => {
    const r = await api.post<{ access_token: string; user: Me }>("/auth/login", { email, password });
    tokenStore.set(r.access_token);
    setMe(r.user);
  };
  const logout = () => { void api.post("/auth/logout",{}).catch(()=>{}).finally(()=>{tokenStore.clear();setMe(null);location.href="/login";}); };
  const can = (p: string) => !!me?.permissions.includes(p);
  return <AuthCtx.Provider value={{ me, loading, login, logout, can }}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
