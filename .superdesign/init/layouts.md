# Shared layouts

Refreshed 9 October 2026 from the implemented local frontend. CSS cascade: globals.css, studio.css, workspace.css. The six-chapter calculator replaces the rejected three-stage layout; the existing canvas draft retains its version history.

## frontend/app/layout.tsx

```tsx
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
```

## frontend/components/Calculator.tsx — WorkspaceShell

```tsx
function WorkspaceShell({ hasResult = false, children }: { hasResult?: boolean; children: React.ReactNode }) {
  return <div className={`workspace-shell studio-workspace atlas-workspace ${hasResult ? "atlas-report-workspace" : ""}`}>
    <main className="workspace-main"><header className="studio-product-bar"><Brand /><span>Decision studio <i />{hasResult ? "Your report" : "Guided workspace"}</span></header>{children}<footer className="studio-workspace-footer"><span>GreenInvest Pakistan · Screening support, not a final engineering design.</span><Link href="/impact/">View project impact <ArrowIcon /></Link></footer></main>
  </div>;
}
```

Input chapters use one pine guide; results use one contents index. No outer icon rail or duplicate drawer is rendered. Below 700px the input chapters become a compact numbered strip; report chapters use a two-column contents layout. The brand links home; public impact remains linked in the footer.
