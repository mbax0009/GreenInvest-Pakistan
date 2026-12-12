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
