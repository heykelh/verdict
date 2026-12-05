import type { Metadata } from "next";

export const metadata: Metadata = {
  metadataBase: new URL("https://www.autoverdicts.fr"),
  title: "AutoVerdicts, le verdict sur une voiture avant de l'acheter",
  description:
    "Collez le lien d'une annonce Leboncoin, La Centrale, AutoScout24, mobile.de ou Kleinanzeigen : bilan noté sur 20, moteur identifié et ses défauts connus, prix du marché, coût réel en France et questions à poser au vendeur.",
  applicationName: "AutoVerdicts",
  openGraph: {
    title: "AutoVerdicts",
    description: "Le verdict sur une voiture d'occasion, avant de l'acheter.",
    siteName: "AutoVerdicts",
    locale: "fr_FR",
    type: "website",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Anton&family=Oswald:wght@400;500;600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body style={{
        margin: 0, minHeight: "100vh", color: "#17140d",
        fontFamily: '"Oswald", system-ui, sans-serif',
        background: "radial-gradient(ellipse at 50% 0%, #e7d9af 0%, #cdb985 55%, #aa9565 100%)",
        backgroundAttachment: "fixed",
      }}>
        {children}
      </body>
    </html>
  );
}
