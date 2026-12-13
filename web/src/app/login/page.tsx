"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { AuthView } from "@/components/AuthView";
import { getToken } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();

  // An existing session goes straight to the workspace; the page there
  // validates the token and falls back to the sign-in form if it expired.
  useEffect(() => {
    if (getToken()) router.replace("/");
  }, [router]);

  return <AuthView onAuthenticated={() => router.replace("/")} />;
}
