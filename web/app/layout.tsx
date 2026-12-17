import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL("https://atlas.lzmesh.com"),
  title: {
    default: "ATLAS · Live Meshtastic RF Map",
    template: "%s · ATLAS",
  },
  description:
    "Explore live Meshtastic network activity, observed RF coverage, node positions, packet paths, telemetry, and evidence across the LZMesh region, including Joplin, Springfield, Branson, southwest Missouri, southeast Kansas, northeast Oklahoma, and northwest Arkansas.",
  keywords: [
    "ATLAS",
    "LZMesh",
    "Meshtastic",
    "Meshtastic map",
    "Meshtastic live map",
    "Meshtastic nodes",
    "LoRa mesh network",
    "RF coverage map",
    "off-grid communication",
    "Joplin Meshtastic",
    "Springfield Meshtastic",
    "Branson Meshtastic",
    "southwest Missouri",
    "northwest Arkansas",
    "southeast Kansas",
    "northeast Oklahoma",
  ],
  applicationName: "ATLAS Live RF Map",
  authors: [{ name: "LZMesh", url: "https://lzmesh.com" }],
  creator: "LZMesh",
  publisher: "LZARC LLC",
  category: "technology",
  alternates: { canonical: "/" },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      "max-image-preview": "large",
      "max-snippet": -1,
      "max-video-preview": -1,
    },
  },
  openGraph: {
    type: "website",
    url: "/",
    siteName: "ATLAS Live RF Map",
    title: "ATLAS · Live Meshtastic RF Map",
    description:
      "Live, evidence-based Meshtastic RF activity, network telemetry, node positions, packet paths, and coverage for Joplin, Springfield, Branson, and the greater LZMesh region.",
    locale: "en_US",
  },
  twitter: {
    card: "summary",
    title: "ATLAS · Live Meshtastic RF Map",
    description:
      "Explore live Meshtastic RF activity, nodes, packet paths, telemetry, and coverage across Joplin, Springfield, Branson, and the LZMesh region.",
  },
  other: {
    "codex-preview": "development",
    "geo.region": "US-MO",
    "geo.placename": "Joplin, Springfield, and Branson",
  },
  icons: { icon: "/favicon.svg", shortcut: "/favicon.svg" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var t=localStorage.getItem("atlas-theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t;}catch(e){}})();`,
          }}
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
