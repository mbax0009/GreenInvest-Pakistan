import Link from 'next/link';
import { Brand } from '@/components/Brand';
import { OwnerImpactDashboard } from '@/components/OwnerImpactDashboard';

export default function OwnerImpactPage() {
  return <main className='owner-page'>
    <nav className='owner-nav'>
      <Brand />
      <div><span>Owner impact control</span><Link href='/impact/'>Public impact</Link><Link href='/'>Public site</Link></div>
    </nav>
    <div className='owner-page-content'><OwnerImpactDashboard /></div>
    <footer className='owner-footer'>Private GreenInvest project-evaluation view</footer>
  </main>;
}
