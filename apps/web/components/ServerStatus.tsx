"use client";
// Voyant du serveur d'analyse : vert prêt, orange réveil en cours, rouge injoignable (avec
// « Réessayer », qui relance le réveil : un serveur Render endormi n'a pas besoin d'être redémarré).
import { useEffect, useState } from "react";
import { SERVER_LABEL, type ServerState } from "@/lib/server";

const COLORS: Record<ServerState, string> = {
  verif: "#8a8f98",
  reveil: "#d98e04",
  pret: "#2f8a3e",
  injoignable: "#c0392b",
};

export default function ServerStatus({
  state, onRetry, variant = "site",
}: { state: ServerState; onRetry: () => void; variant?: "site" | "admin" }) {
  const color = COLORS[state];
  // Compteur pendant le réveil, pour voir que ça avance.
  const [sec, setSec] = useState(0);
  useEffect(() => {
    if (state !== "reveil") { setSec(0); return; }
    const t0 = Date.now();
    const id = window.setInterval(() => setSec(Math.round((Date.now() - t0) / 1000)), 1000);
    return () => window.clearInterval(id);
  }, [state]);
  const admin = variant === "admin";
  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        display: "inline-flex", alignItems: "center", gap: 8, flexWrap: "wrap",
        fontSize: admin ? 12 : 13, marginTop: admin ? 10 : 8,
        fontFamily: admin ? "inherit" : undefined, color: admin ? "#F4E9C9" : "inherit",
        opacity: state === "pret" ? 0.85 : 1,
      }}
    >
      <span
        aria-hidden="true"
        style={{
          width: 9, height: 9, borderRadius: "50%", background: color, flex: "0 0 auto",
          boxShadow: state === "reveil" ? `0 0 0 3px ${color}33` : "none",
          animation: state === "reveil" || state === "verif" ? "srvpulse 1.2s ease-in-out infinite" : "none",
        }}
      />
      <span>{SERVER_LABEL[state]}{state === "reveil" && sec > 0 ? ` ${sec} s` : ""}</span>
      {state === "injoignable" && (
        <button
          type="button"
          onClick={onRetry}
          style={{
            font: "inherit", fontSize: 12, padding: "2px 10px", borderRadius: 999, cursor: "pointer",
            border: `1px solid ${color}`, background: "transparent", color: admin ? "#F4E9C9" : "inherit",
          }}
        >
          Réessayer
        </button>
      )}
      <style>{`@keyframes srvpulse{0%,100%{opacity:1}50%{opacity:.35}}`}</style>
    </div>
  );
}
