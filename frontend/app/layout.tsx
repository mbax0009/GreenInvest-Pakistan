import type { Metadata } from "next";
import { ImpactSync } from "@/components/ImpactSync";
import "./globals.css";
import "./studio.css";
import "./workspace.css";

export const metadata: Metadata = {
  metadataBase: new URL("https://greeninvest-pakistan.vercel.app"),
  title: "GreenInvest Pakistan | Make a clearer solar decision",
  description:
    "Pakistan-focused solar, battery and inverter screening based on your electricity use, bill, budget and backup needs.",
  icons: {
    icon: "/brand/greeninvest-logo-compact.png",
    shortcut: "/brand/greeninvest-logo-compact.png",
    apple: "/brand/greeninvest-logo-compact.png",
  },
  openGraph: {
    title: "GreenInvest Pakistan",
    description: "Know whether solar fits your home or business—and what to install.",
    type: "website",
    images: [
      {
        url: "/brand/greeninvest-logo-detailed.png",
        width: 2172,
        height: 724,
        alt: "GreenInvest Pakistan",
      },
    ],
  },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body><ImpactSync />{children}</body>
    </html>
  );
}
