import Link from "next/link";
import { Brand } from "@/components/Brand";
import { HomeNavigation } from "@/components/HomeNavigation";
import { HomeImpactSnapshot } from "@/components/HomeImpactSnapshot";
import { ArrowIcon, CheckIcon, DownloadIcon } from "@/components/Icons";

const windowsRelease = "https://github.com/mbax0009/GreenInvest-Pakistan/releases/latest/download/GreenInvest-Windows-x64.zip";

export default function HomePage() {
  return <main className="home-page studio-home" id="top">
    <section className="studio-night">
      <HomeNavigation />
      <div className="studio-hero page-width">
        <div>
          <p className="studio-kicker"><i />Independent solar decision support</p>
          <h1>A better<br />energy<br /><em>decision.</em></h1>
          <p className="studio-hero-copy">Before you invest in solar, know what fits your life, your electricity use and your budget.</p>
          <div className="studio-actions">
            <Link className="button button-lime" href="/calculator/?mode=recommend">Find my system <ArrowIcon /></Link>
            <Link className="button studio-button-outline" href="/calculator/?mode=quote">Check a quote <ArrowIcon /></Link>
          </div>
          <p className="studio-hero-note">For homes, businesses and industry in Pakistan.</p>
          <a className="studio-windows-cue" href="#windows"><DownloadIcon /><span>Prefer the Windows app?<small>Standalone download · No Python or Node needed</small></span><ArrowIcon /></a>
        </div>
        <aside className="studio-energy-scene" aria-label="Questions GreenInvest answers">
          <div className="studio-scene-label"><span>Your energy, considered.</span><span>Solar · Storage · Investment</span></div>
          <div className="studio-solar-array" aria-hidden="true"><span>Turn sunlight into a considered investment.</span><div className="studio-panels" /></div>
          <div className="studio-decision-sheet">
            <div className="studio-sheet-top"><span>Your decision brief</span><span>GreenInvest</span></div>
            <h2>Clarity before commitment.</h2>
            <dl>
              <div><dt>What should I install?</dt><dd>Solar + storage + inverter</dd></div>
              <div><dt>What will it cost?</dt><dd>Your budget, checked</dd></div>
              <div><dt>What will my bill become?</dt><dd>Month-by-month estimate</dd></div>
            </dl>
            <p><CheckIcon />One recommendation. The reasons behind it.</p>
          </div>
        </aside>
      </div>
      <div className="studio-pathway page-width"><span><b>01</b> Your electricity use</span><ArrowIcon /><span><b>02</b> Your system & constraints</span><ArrowIcon /><span><b>03</b> Your investment decision</span></div>
    </section>

    <section className="studio-section page-width" id="choose">
      <div className="studio-section-head"><div><p className="studio-label">Choose your starting point</p><h2>Two ways in.<br />One clearer answer.</h2></div><p>Exploring solar for the first time or weighing an installer’s proposal? Start with the decision in front of you.</p></div>
      <div className="studio-journeys">
        <article className="studio-journey">
          <span className="studio-journey-number">01 / Build a recommendation</span>
          <h3>What’s the right<br />system for me?</h3>
          <p>Find a solar and battery pathway shaped around your use, priorities and practical limits.</p>
          <dl><div><dt>You bring</dt><dd>Electricity use, budget, roof and backup needs.</dd></div><div><dt>You get</dt><dd>System size, cost, expected bill and a clear next step.</dd></div></dl>
          <Link className="studio-text-link" href="/calculator/?mode=recommend">Build my recommendation <ArrowIcon /></Link>
        </article>
        <article className="studio-journey studio-journey-quote">
          <span className="studio-journey-number">02 / Evaluate a proposal</span>
          <h3>Is this quote<br />worth considering?</h3>
          <p>Look beyond the headline price. Check the proposed equipment against what you actually need.</p>
          <dl><div><dt>You bring</dt><dd>Quoted solar, inverter, battery and itemised prices.</dd></div><div><dt>You get</dt><dd>Sizing checks, financial trade-offs and issues to clarify.</dd></div></dl>
          <Link className="studio-text-link" href="/calculator/?mode=quote">Check my installer quote <ArrowIcon /></Link>
        </article>
      </div>
    </section>

    <section className="studio-report-section" id="evidence"><div className="page-width studio-report-layout">
      <div><p className="studio-label">A decision, not a wall of numbers</p><h2>The answer first.<br />The detail when<br />you need it.</h2><p className="studio-body">See the recommendation, the system and the expected outcome together. Then explore the evidence at your own pace.</p>
        <div className="studio-feature-list">
          <div><span>01</span><p><b>Understand the trade-off</b><br />Compare financial value, backup and bill targets.</p></div>
          <div><span>02</span><p><b>Look inside the battery decision</b><br />Separate outage protection from investment return.</p></div>
          <div><span>03</span><p><b>Test what could change</b><br />Run sensitivity and Monte Carlo only when you choose.</p></div>
        </div>
      </div>
      <aside className="studio-report-preview" aria-label="Report structure preview, not a calculated result">
        <div className="studio-preview-notice"><span>Report structure preview</span><span>Not a calculated result</span></div>
        <div className="studio-preview-verdict"><span>Your recommendation</span><h3>A clear pathway.<br />With practical next steps.</h3><p>GreenInvest explains whether to proceed, what fits and what needs checking before you commit.</p></div>
        <div className="studio-preview-specs"><div><span>Solar array</span><b>— kW</b></div><div><span>Battery storage</span><b>— kWh</b></div><div><span>Inverter</span><b>— kW</b></div></div>
        <div className="studio-preview-bottom"><div><span>Estimated investment</span><strong>PKR —</strong></div><div><span>Future monthly bill</span><strong>PKR —</strong></div></div>
      </aside>
    </div></section>

    <section className="studio-section page-width" id="how">
      <div className="studio-section-head"><div><p className="studio-label">Designed around your situation</p><h2>From your bill<br />to your next move.</h2></div><p>Use a typical month to begin, or bring a full year of electricity data. Keep assumptions editable and your priorities visible.</p></div>
      <div className="studio-process">
        <article><span>01</span><h3>Set the context</h3><p>Your city, property and electricity connection establish the starting point.</p></article>
        <article><span>02</span><h3>Build the energy picture</h3><p>Seasonal use, bills and targets show the outcome you need.</p></article>
        <article><span>03</span><h3>Make the decision</h3><p>Budget, roof space and backup requirements shape the feasible pathways.</p></article>
      </div>
    </section>

    <HomeImpactSnapshot />

    <section className="studio-section page-width" id="windows">
      <div className="studio-download">
        <div><p className="studio-label">GreenInvest for Windows</p><h2>Your energy workspace.<br />On your own computer.</h2><p>Use the standalone Windows app for local calculations. Keep the same guided experience, detailed analysis and downloadable evidence.</p><a className="button button-lime" href={windowsRelease}>Download for Windows <DownloadIcon /></a><p className="studio-download-note">Extract the complete ZIP before opening the app. Calculations run locally; online services and feedback need an internet connection.</p></div>
        <div className="studio-window"><div className="studio-window-top"><Brand /><span>Windows workspace</span></div><h3>All the depth.<br />One focused workspace.</h3><p>Guided inputs · Quote review · Battery analysis<br />Bill accounting · Risk tools · Saved plans</p><div className="studio-window-status"><span>Local calculations</span><b>Your machine</b></div></div>
      </div>
      <aside className="studio-disclosure"><span aria-hidden="true">↳</span><div><h2>Your final utility bill may include more.</h2><p>Utility bills can contain taxes, duties, fuel and quarterly adjustments, surcharges and other charges. Equipment prices also vary. Confirm your applicable tariff and an itemised quotation before investing.</p></div></aside>
    </section>
    <section className="studio-closing page-width"><h2>Make the next move<br />an informed one.</h2><Link className="button button-dark" href="/calculator/?mode=recommend">Start my solar decision <ArrowIcon /></Link></section>
    <footer className="studio-footer page-width"><div><Brand /><nav aria-label="Footer navigation"><Link href="/impact/">Project impact</Link><a href="https://github.com/mbax0009/GreenInvest-Pakistan/releases">Downloads & releases</a><a href="https://github.com/mbax0009/GreenInvest-Pakistan/blob/main/PRIVACY.md">Privacy</a><a href="https://github.com/mbax0009/GreenInvest-Pakistan/issues">Support</a></nav></div><p>Screening support, not an installer’s engineering design or a guaranteed financial outcome. Homes through commercial and industrial projects, including solar screening up to 4 MW.</p></footer>
  </main>;
}
