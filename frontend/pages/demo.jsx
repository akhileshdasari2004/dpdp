// The restricted demonstration. The demo server serves an exact list of files, so this page ships no Next.js
// runtime: Next renders the markup at build time and public/demo.js (textContent only) does the rest.
import Head from "next/head";
import { Mark } from "../components/Mark";

export const config = { unstable_runtimeJS: false };

export default function Demo() {
  return (
    <>
      <Head>
        <meta httpEquiv="Content-Security-Policy" content="default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'self'; connect-src 'self'" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <meta name="color-scheme" content="light dark" />
        <title>GDPR Shield: privacy demonstration</title>
        <link rel="icon" href="data:," />
        <link rel="stylesheet" href="style.css" />
        <script src="demo.js" defer />
      </Head>
      <a className="skip-link" href="#content">Skip to content</a>
      <div className="site">
        <header className="site-top">
          <div className="site-top-inner">
            <a className="site-brand" href="landing.html">
              <Mark />
              <span>GDPR Shield</span><span className="brand-sub">Privacy demonstration</span>
            </a>
            <nav className="site-nav" aria-label="Site">
              <ul>
                <li><a href="landing.html">About this build</a></li>
              </ul>
            </nav>
          </div>
        </header>

        <main id="content" className="site-main" tabIndex={-1}>
          <div className="demo-hero">
            <h1>Watch personal data stop at the gateway</h1>
            <p className="lede">Pick a synthetic scenario. The real detection and policy code runs on it, and you see what a model would receive.</p>
            <p className="hero-note" id="mode-note">The provider is a <strong>simulated mock</strong> and no model is used. The text is fixed: you cannot type your own. Admin, policy and evaluation functions are not available here.</p>
          </div>

          <div className="demo-workspace">
            <section aria-labelledby="scenarios-title">
              <h2 id="scenarios-title" className="visually-hidden">Scenarios</h2>
              <p id="scenarios-status" className="muted" role="status">Loading scenarios…</p>
              <ul id="scenario-list"></ul>
            </section>

            <section className="demo-result" aria-labelledby="result-title" aria-live="polite">
              <h2 id="result-title" className="visually-hidden">Result</h2>
              <div id="result-empty" className="empty demo-empty"><strong>Choose a scenario to run it.</strong><span>You will see the text that was sent, what the model would receive, the policy decision and the restored reply.</span></div>
              <div id="result" hidden>
                <p id="outcome" className="notice" role="status"></p>
                <div className="crossing">
                  <div className="side">
                    <div className="side-head"><h3>Original text (synthetic)</h3><span id="detected-badge" className="badge"></span></div>
                    <div id="original" className="doc"></div>
                  </div>
                  <div className="boundary" aria-hidden="true"><span className="gate"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M3 2.5v11M13 2.5v11M5.5 8h5M8.5 6l2 2-2 2"/></svg></span></div>
                  <div className="side received">
                    <div className="side-head"><h3>The provider receives</h3><span id="sent-badge" className="badge"></span></div>
                    <div id="provider-input" className="doc mono-doc"></div>
                  </div>
                </div>
                <ol className="pipeline" id="pipeline" aria-label="Request stages"></ol>
                <div className="table-wrap">
                  <table className="table-tight">
                    <thead><tr><th scope="col">Type</th><th scope="col">Value</th><th scope="col">Action</th><th scope="col" className="num">Score</th></tr></thead>
                    <tbody id="entities"></tbody>
                  </table>
                </div>
                <div className="cols-even">
                  <div><p className="out-label">Simulated provider reply (mock, no model)</p><pre id="provider-reply" className="out" tabIndex={0}></pre></div>
                  <div><p className="out-label">Restored for the caller</p><pre id="restored" className="out" tabIndex={0}></pre></div>
                </div>
                <p className="help">Audit record <span id="request-id" className="mono"></span> holds counts, status and policy version. It holds no text. Detection can miss values and can mask ordinary words.</p>
              </div>
            </section>
          </div>

          <section className="panel demo-activity" aria-labelledby="summary-title">
            <div className="panel-head"><h2 id="summary-title">Demonstration activity</h2></div>
            <p id="summary" className="muted" role="status">Loading…</p>
          </section>
        </main>

        <footer className="site-foot">
          <div className="site-foot-inner">
            <p>Synthetic data only. The simulated provider never calls a model. Nothing on this page is legal advice.</p>
          </div>
        </footer>
      </div>
    </>
  );
}
