"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function RootPage() {
  const router = useRouter();

  useEffect(() => {
    // Check if user has an active session, default to chat
    router.replace("/chat");
  }, [router]);

  return (
    <div className="h-screen w-full flex items-center justify-center bg-background text-foreground">
      <div className="text-xs text-muted-foreground animate-pulse">
        Opening GR Sarthi...
      </div>
    </div>
  );
}
