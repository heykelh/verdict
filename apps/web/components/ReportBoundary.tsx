"use client";
// Si l'affichage du bilan plante (donnée inattendue), le client voit un message clair au lieu
// d'une page blanche, et l'incident est noté dans le journal de l'admin.
import { Component, type ReactNode } from "react";
import { reportIncident } from "@/lib/incident";

type Props = { children: ReactNode; url?: string | null; source?: string | null };

export default class ReportBoundary extends Component<Props, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error) {
    reportIncident({ kind: "affichage", url: this.props.url, source: this.props.source,
      detail: `${error.name}: ${error.message}`.slice(0, 600) });
  }

  render() {
    if (this.state.failed) {
      return (
        <div className="lc-errbox" role="alert">
          <strong>Le bilan n'a pas pu s'afficher</strong>
          <p>Un élément inattendu de cette annonce a empêché l'affichage. Le problème nous a été signalé automatiquement ; réessayez dans quelques heures ou avec une autre annonce.</p>
        </div>
      );
    }
    return this.props.children;
  }
}
