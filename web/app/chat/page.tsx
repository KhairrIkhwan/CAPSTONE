"use client";
// Standalone public consultation page for visitors arriving at /chat.

import { useEffect, useState } from "react";
import Guest from "@/components/guest";
import { api, Config } from "@/lib/data";

export default function PublicChat() {
  const [config, setConfig] = useState<Config>();
  const [error, setError] = useState("");
  useEffect(() => {
    // Load deployment flags so guest chat can show only integrations enabled by the server.
    api<Config>("config").then(setConfig).catch(e => setError(e.message));
  }, []);
  if (!config) return <main className="p-8" role="status">{error || "Loading tuition assistant…"}</main>;
  // Only an explicitly selected website form or demo workspace opens the portal.
  return <Guest config={config} openPortal={() => location.assign("/")} />;
}
