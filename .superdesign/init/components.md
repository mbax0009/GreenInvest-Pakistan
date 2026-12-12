# Shared primitives

Refreshed 9 October 2026. Next.js static export, React, native HTML and scoped vanilla CSS. No new component framework, remote font or animation package.

## frontend/components/Brand.tsx

```tsx
import Link from "next/link";

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className={`brand ${compact ? "brand-compact" : ""}`} aria-label="GreenInvest Pakistan home">
      <span className="brand-mark" aria-hidden="true">
        <img src="/brand/greeninvest-logo-compact.png" alt="" width="44" height="44" />
      </span>
      <span className="brand-copy"><b>GreenInvest</b><small>Pakistan</small></span>
    </Link>
  );
}
```

## frontend/components/Icons.tsx

```tsx
import type { ReactNode, SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

function IconBase({ children, ...props }: IconProps & { children: ReactNode }) {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{children}</svg>;
}

export const ArrowIcon = (props: IconProps) => <IconBase {...props}><path d="M5 12h14M13 6l6 6-6 6" /></IconBase>;
export const HomeIcon = (props: IconProps) => <IconBase {...props}><path d="m3 11 9-8 9 8" /><path d="M5 10v10h14V10M9 20v-6h6v6" /></IconBase>;
export const FormIcon = (props: IconProps) => <IconBase {...props}><path d="M5 3h14v18H5zM8 7h8M8 11h8M8 15h5" /></IconBase>;
export const BatteryIcon = (props: IconProps) => <IconBase {...props}><rect x="3" y="7" width="17" height="10" rx="2" /><path d="M20 10h2v4h-2M7 10v4M11 10v4M15 10v4" /></IconBase>;
export const ChartIcon = (props: IconProps) => <IconBase {...props}><path d="M4 19V9M10 19V5M16 19v-7M22 19H2" /></IconBase>;
export const ShieldIcon = (props: IconProps) => <IconBase {...props}><path d="M12 3 20 6v5c0 5-3.2 8.3-8 10-4.8-1.7-8-5-8-10V6z" /><path d="m8.5 12 2.2 2.2 4.8-5" /></IconBase>;
export const MenuIcon = (props: IconProps) => <IconBase {...props}><path d="M4 7h16M4 12h16M4 17h16" /></IconBase>;
export const SunIcon = (props: IconProps) => <IconBase {...props}><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></IconBase>;
export const QuoteIcon = (props: IconProps) => <IconBase {...props}><path d="M6 3h12v18H6zM9 7h6M9 11h6M9 15h3" /><path d="m14 16 1.5 1.5L19 14" /></IconBase>;
export const CheckIcon = (props: IconProps) => <IconBase {...props}><path d="m5 12 4 4L19 6" /></IconBase>;
export const DownloadIcon = (props: IconProps) => <IconBase {...props}><path d="M12 3v12M7 10l5 5 5-5M4 21h16" /></IconBase>;
export const ChevronIcon = (props: IconProps) => <IconBase {...props}><path d="m7 10 5 5 5-5" /></IconBase>;
```

## Calculator visual composition

- CHAPTERS: Your property, Electricity use, Bill goal, Design limits, Equipment pricing, Review & calculate.
- ContextStep: Home/Business/Industry shortcuts, all property categories, searchable city, connection and quote fields.
- EnergyStep: typical average, exact twelve-month inputs and seasonal preview.
- BillGoalStep: current bill, priority, explicit bill goal and tariff disclosure.
- GuardrailsStep: budget, roof/site, backup, future load, bill adjustments, expert overrides and imports.
- EquipmentPricing: market average, five joint bands, component selection/manual rates and catalogue comparison.
- ReviewStep: actual input summary with per-chapter Edit controls and explicit override notice.
- ResultView: seven-chapter contents, verdict, configuration diagram, financial ledger and native expandable component evidence. Existing DetailedAnalysis and lazy ResultCharts retained.
- CalculationProgress: truthful engine stage/detail and measured elapsed time, no invented percentage/ETA.

WorkspaceShell has no redundant outer icon rail or drawer. Its brand links home; impact is linked in the footer. See frontend/app/workspace.css for actual input/report/impact compositions. Owner dashboard is not design-upload context.
