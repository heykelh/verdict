// Ancienne page d'analyse, remplacée par l'accueil : redirection permanente.
import { redirect } from "next/navigation";

export default function Analyse() {
  redirect("/");
}
