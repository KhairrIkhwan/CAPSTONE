"use client";

import { useEffect, useState } from "react";
import Guest from "@/components/guest";
import { api, Config } from "@/lib/data";

export default function PublicChat() {
  const [config, setConfig] = useState<Config>();
  const [error, setError] = useState("");
  useEffect(() => {
    api<Config>("config").then(setConfig).catch(e => setError(e.message));
  }, []);
  if (!config) return <main className="p-8" role="status">{error || "Loading tuition assistant…"}</main>;
  return <Guest config={config} complete={() => location.replace("/")} />;
}
