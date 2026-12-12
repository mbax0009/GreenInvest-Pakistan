import Link from "next/link";
import { Brand } from "@/components/Brand";
import { ImpactDashboard } from "@/components/ImpactDashboard";
import { ArrowIcon, ShieldIcon } from "@/components/Icons";

export default function ImpactPage() {
  return <main className="impact-page studio-home atlas-impact">
    <header className="impact-nav page-width"><Brand /><nav><Link href="/">Home</Link><Link href="/#windows">Windows app</Link><Link className="button button-dark button-small" href="/calculator/?mode=recommend">Start my decision <ArrowIcon /></Link></nav></header>
    <section className="impact-hero"><div className="page-width atlas-impact-heading"><div><span className="eyebrow eyebrow-light"><i />Recorded project activity</span><h1>What GreenInvest<br /><em>has assessed.</em></h1><p>Real calculator activity. Practical decisions explored. A growing picture of how people consider solar.</p></div><aside><ShieldIcon /><h2>Activity, not promises.</h2><p>These totals describe recorded assessments and optional feedback. They don’t claim completed installations or realised savings.</p><Link href="/calculator/?mode=quote">Have a proposal to check? <ArrowIcon /></Link></aside></div></section>
    <div className="page-width impact-content"><ImpactDashboard /></div>
    <footer className="studio-footer"><div className="page-width"><Brand /><p>Anonymous assessment records. No names or account numbers.</p><Link href="/calculator/?mode=recommend">Start a decision <ArrowIcon /></Link></div></footer>
  </main>;
}
