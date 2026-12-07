// Enveloppe de toutes les pages /admin : logo en haut de page et bouton flottant « Conso Apify ».
import ConsoApify from "@/components/ConsoApify";
import Logo from "@/components/Logo";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <div style={{ maxWidth: 1100, margin: "0 auto", padding: "16px 16px 0" }}>
        <a href="/" aria-label="AutoVerdicts, accueil" style={{ textDecoration: "none" }}><Logo height={26} /></a>
      </div>
      {children}
      <ConsoApify />
    </>
  );
}
