// The product page. It ships no JavaScript: Next.js renders it to plain HTML at build time.
// The two raw insertions below are files from this repository, read at build time. No runtime data reaches them.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import Head from "next/head";

export const config = { unstable_runtimeJS: false };

const DIAGRAM_COLOURS = ["#050807", "#223529", "#0c120e", "#243a2d", "#0c1f14", "#3ddc84", "#080d0a", "#7a3b45", "#eef5f0", "#9db0a3", "#cfe0d5", "#ffa03a", "#a7f3c8", "#ff7a6b", "#5f7a69"];
const GLYPHS = ["3308 1424", "fe5c a91b", "7d0e 4c62", "b5f1 09ad", "c2a8 66e3", "1f9b d470", "e64a 2b8c", "905d f3a7"];

export function getStaticProps() {
  const read = (path, encoding) => readFileSync(join(process.cwd(), path), encoding);
  let diagram = read("public/architecture.svg", "utf8");
  DIAGRAM_COLOURS.forEach((colour, i) => {
    diagram = diagram.replaceAll("fill:" + colour, "fill:var(--a" + i + ")").replaceAll("stroke:" + colour, "stroke:var(--a" + i + ")");
  });
  diagram = diagram.replace('font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,system-ui,sans-serif', "font-family:var(--sans)");
  const rain = Array.from({ length: 26 }, (_, i) => (createHash("sha256").update(String(i)).digest("hex").slice(0, 48) + " ").repeat(2));
  return { props: { css: read("content/landing.css", "utf8"), diagram, rain, shot: read("content/workspace.jpg", "base64") } };
}

const Logo = () => (
  <svg viewBox="0 0 24 24" aria-hidden="true">
    <path d="M7 4v16M17 4v16" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
    <path d="M7 12h10" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeDasharray="2.5 3.5" />
  </svg>
);
const Mk = ({ at, children }) => <span className={"mk mk-" + at}>{children}</span>;
const Tok = ({ at, name }) => <span className={at ? "tok on-" + at : "tok"}>{"<" + name}<i>_33081424fe5c</i>{">"}</span>;
const K = ({ children }) => <span className="k">{children}</span>;
const S = ({ children }) => <span className="s">{children}</span>;
const Raw = ({ type, children }) => <em data-type={type}>{children}</em>;

const LEDGER = [["PERSON", "Oliver Thornbury", "0.85", "mask"], ["EMAIL_ADDRESS", "oliver.thornbury@example.org", "1.00", "mask"],
  ["PHONE_NUMBER", "+44 20 7946 0958", "0.75", "mask"],
  ["IBAN_CODE", "GB82 WEST 1234 5698 7654 32", "1.00", "mask"], ["CREDIT_CARD", "4111 1111 1111 1111", "1.00", "block"]];

function Bar({ name, note, pct, missed, off }) {
  return (
    <div className={off ? "bar off" : "bar"}>
      <span>{name}<small>{note}</small></span>
      <svg viewBox="0 0 100 14" preserveAspectRatio="none" aria-hidden="true"><rect className="bg" width="100" height="14" /><rect className="v" width={pct} height="14" /></svg>
      <strong>{pct + "%"}</strong>
      <span className="miss">{missed + " of 1,773 missed"}</span>
    </div>
  );
}

export default function Landing({ css, diagram, rain, shot }) {
  return (
    <>
      <Head>
        <meta httpEquiv="Content-Security-Policy" content="default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'none'; img-src 'self' data:; base-uri 'none'; form-action 'self'" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <meta name="description" content="Self-hosted AI privacy engineering infrastructure: a privacy API, Python and TypeScript clients, engine comparison on synthetic data, a policy quality gate and a language model gateway." />
        <title>GDPR Shield — AI Privacy Engineering Infrastructure.</title>
        <style dangerouslySetInnerHTML={{ __html: css }} />
      </Head>
      <a className="skip" href="#main">Skip to content</a>
      <div className="stage-dark">
        <div className="rain" aria-hidden="true">{rain.map((line, i) => <span key={i}>{line}</span>)}</div>
        <header className="wrap">
          <nav className="nav" aria-label="Site">
            <a className="brand" href="landing.html"><Logo /><span>GDPR Shield</span></a>
            <ul>
              <li><a href="#how">How it works</a></li>
              <li><a href="#architecture">Architecture</a></li>
              <li><a href="#evidence">Evidence</a></li>
              <li className="keep"><a href="index.html#/api">API reference</a></li>
              <li className="keep"><a href="index.html">Console</a></li>
            </ul>
            <a className="btn small" href="demo.html">Open demo</a>
          </nav>
        </header>
        <div className="hero wrap">
          <div className="hero-top">
            <div>
              <h1>AI Privacy <span>Engineering Infrastructure.</span></h1>
              <p className="lede">Detect, redact and control sensitive data through an API or a gateway, and test each policy change before it ships.</p>
              <div className="actions">
                <a className="btn primary" href="demo.html">Open interactive demo</a>
                <a className="btn" href="index.html#/api">Read the API reference</a>
              </div>
            </div>
            <ul className="facts">
              <li><b>Self-hosted</b>Listens on 127.0.0.1 by default</li>
              <li><b>Allow, mask or block</b>Versioned policy, per type</li>
              <li><b>English, German, French</b>Detection runs locally</li>
            </ul>
          </div>

          <figure className="viz run" aria-label="Illustration of one request crossing the gateway, with synthetic data">
            <div className="flow">
              <div className="head" style={{ "--o": 1 }}>Your application <small>sends</small></div>
              <div className="gate" aria-hidden="true">
                <div className="glyphs">{[...GLYPHS, ...GLYPHS, ...GLYPHS].map((g, i) => <span key={i}>{g}</span>)}</div>
                <span className="pulse go" /><span className="pulse back" /><b><Logo /></b>
              </div>
              <div className="head" style={{ "--o": 3 }}>The model <small>receives</small></div>
              <div className="cell" style={{ "--o": 2 }}>
                <span className="what">Request</span>
                Ticket 48213. Requester: <Mk at="h1">Oliver Thornbury</Mk>, contact <Mk at="h2">oliver.thornbury@example.org</Mk>, phone <Mk at="h3">+44 20 7946 0958</Mk>. Refund to IBAN <Mk at="h5">GB82 WEST 1234 5698 7654 32</Mk>, please confirm.
              </div>
              <div className="cell mono" style={{ "--o": 4 }}>
                <span className="what">Masked request</span>
                Ticket 48213. Requester: <Tok at="p1" name="PERSON_1" />, contact <Tok at="p2" name="EMAIL_ADDRESS_1" />, phone <Tok at="p3" name="PHONE_NUMBER_1" />. Refund to IBAN <Tok at="p5" name="IBAN_CODE_1" />, please confirm.
              </div>
              <div className="cell" style={{ "--o": 7 }}>
                <span className="what">Reply, restored for you</span>
                <span className="on-res">Refund noted for <span className="ok-mark">Oliver Thornbury</span>, confirmation to <span className="ok-mark">oliver.thornbury@example.org</span>.</span>
              </div>
              <div className="cell mono" style={{ "--o": 6 }}>
                <span className="what">Model reply</span>
                <span className="on-rep">Refund noted for <Tok name="PERSON_1" />, confirmation to <Tok name="EMAIL_ADDRESS_1" />.</span>
              </div>
              <div className="cell" style={{ "--o": 8 }}>
                <span className="what">A second request</span>
                <span className="slide">Please charge card <span className="card-no">4111 1111 1111 1111</span></span> <span className="stop on-blk">Blocked at the gateway</span>
              </div>
              <div className="cell mono" style={{ "--o": 9 }}>
                <span className="what">What arrives</span>
                <span className="never">Nothing. A blocked request is never forwarded.</span>
              </div>
            </div>
            <figcaption className="viz-foot">
              <span>Illustration with synthetic data, not live processing. The model reply is written for this picture; detections and placeholders follow demo scenario EN-01.</span>
            </figcaption>
          </figure>
        </div>
      </div>

      <main id="main">
        <section className="scene wrap" aria-labelledby="problem-h">
          <h2 id="problem-h">A prompt carries more <span>than the question.</span></h2>
          <p className="sub">Support tickets, forms and notes put names, addresses and account numbers into the text an application sends to a model. This synthetic ticket has four values the gateway picks up.</p>
          <p className="raw reveal">Ticket 48213. Requester: <Raw type="PERSON">Oliver Thornbury</Raw>, contact <Raw type="EMAIL_ADDRESS">oliver.thornbury@example.org</Raw>, phone <Raw type="PHONE_NUMBER">+44 20 7946 0958</Raw>. Refund to IBAN <Raw type="IBAN_CODE">GB82 WEST 1234 5698 7654 32</Raw>, please confirm.</p>
          <p className="sub">All four are found in this text. One short example says nothing about accuracy: on other synthetic data some values get through, and some ordinary words are masked.</p>
        </section>

        <section className="scene wrap story" id="how" aria-labelledby="how-h">
          <div className="lead">
            <h2 id="how-h">One request, <span>four moments.</span></h2>
            <p className="sub">Your application calls the gateway instead of the model. What happens in between is decided by a policy you can read.</p>
            <ol>
              <li><a href="#m-enter">It enters the gateway</a></li>
              <li><a href="#m-decide">Each value gets a decision</a></li>
              <li><a href="#m-masked">The model sees placeholders</a></li>
              <li><a href="#m-restore">The reply is restored</a></li>
            </ol>
          </div>
          <div className="moments">
            <article className="moment reveal" id="m-enter">
              <h3>It enters the gateway</h3>
              <p>One OpenAI-style route with a client key. An unknown route, a detector error or a failed audit write refuses the request.</p>
              <div className="sheet">
                <pre tabIndex={0}><K>POST</K>{" /v1/chat/completions\nAuthorization: Bearer $GDS_CLIENT_API_KEY\n\n{\"model\": \"gds-mock\",\n \"messages\": [{\"role\": \"user\",\n   \"content\": "}<S>{"\"Ticket 48213. Requester: Oliver Thornbury, ...\""}</S>{"}]}"}</pre>
              </div>
            </article>
            <article className="moment reveal" id="m-decide">
              <h3>Each value gets a decision</h3>
              <p>Local recognisers score each span. The policy allows, masks or blocks it by type. A card number stops the whole request.</p>
              <div className="sheet">
                <table>
                  <thead><tr><th scope="col">Type</th><th scope="col" className="hide-s">Value (synthetic)</th><th scope="col" className="num">Score</th><th scope="col">Action</th></tr></thead>
                  <tbody>
                    {LEDGER.map(([type, value, score, action]) => (
                      <tr key={type}><td><code>{type}</code></td><td className="hide-s">{value}</td><td className="num">{score}</td><td><span className={"act " + action}>{action}</span></td></tr>
                    ))}
                  </tbody>
                </table>
                <div className="cap">Output of demo scenarios EN-01 and EN-03 with the default strict policy.</div>
              </div>
            </article>
            <article className="moment reveal" id="m-masked">
              <h3>The model sees placeholders</h3>
              <p>Masked values are replaced before anything is forwarded. The map that links them back is held in memory for this request only.</p>
              <div className="sheet">
                <pre tabIndex={0}>Ticket 48213. Requester: <K>{"<PERSON_1_33081424fe5c>"}</K>, contact <K>{"<EMAIL_ADDRESS_1_33081424fe5c>"}</K>, phone <K>{"<PHONE_NUMBER_1_33081424fe5c>"}</K>. Refund to IBAN <K>{"<IBAN_CODE_1_33081424fe5c>"}</K>, please confirm.</pre>
              </div>
            </article>
            <article className="moment reveal" id="m-restore">
              <h3>The reply is restored</h3>
              <p>The reply is checked, then only the placeholders this request created are swapped back. The audit row records counts and codes, never text.</p>
              <div className="sheet">
                <div className="pair">
                  <div><h4>From the offline mock provider</h4><pre tabIndex={0}>You wrote: ... Requester: <K>{"<PERSON_1_33081424fe5c>"}</K>, contact <K>{"<EMAIL_ADDRESS_1_33081424fe5c>"}</K> ...</pre></div>
                  <div><h4>Returned to your application</h4><pre tabIndex={0}>You wrote: ... Requester: <S>Oliver Thornbury</S>, contact <S>oliver.thornbury@example.org</S> ...</pre></div>
                </div>
                <div className="cap">Excerpt. The mock provider uses no model and says so in every reply.</div>
              </div>
            </article>
          </div>
        </section>

        <section className="scene wrap" id="workspace" aria-labelledby="ws-h">
          <h2 id="ws-h">A workspace for privacy operations, <span>not a dashboard of guesses.</span></h2>
          <p className="sub">Try text in the Playground, read what was recorded, change the policy and export evidence. Every figure comes from the running gateway.</p>
          <div className="shot reveal">
            <img src={"data:image/jpeg;base64," + shot} width="1440" height="900" alt="The Privacy Playground in the operator console: the original synthetic request on the left, the masked text the provider receives on the right, and the request stages underneath." />
          </div>
          <div className="notes">
            <div><h3>Playground</h3><p>Original and masked text side by side, with each placeholder linked to the value it stands for.</p></div>
            <div><h3>Policy Studio</h3><p>Set allow, mask or block per type, see what changes, then save a new version. The YAML stays editable.</p></div>
            <div><h3>Inspector and evidence</h3><p>Metadata for every request, and a dated export that states what it does not prove.</p></div>
          </div>
        </section>

        <section className="scene wrap split" id="developers" aria-labelledby="dev-h">
          <div>
            <h2 id="dev-h">Change the address <span>your application calls.</span></h2>
            <p className="sub">One OpenAI-style chat route, non-streaming in this version. Or call the privacy API to detect, redact or check text with no model call. Any path that is not documented returns 404 and is never forwarded.</p>
            <div className="actions"><a className="btn" href="index.html#/integrate">Integration guide</a></div>
          </div>
          <div className="sheet reveal">
            <pre tabIndex={0}><K>curl</K>{" -sS http://127.0.0.1:8080/v1/chat/completions \\\n  -H "}<S>{"\"Authorization: Bearer $GDS_CLIENT_API_KEY\""}</S>{" \\\n  -H "}<S>{"\"Content-Type: application/json\""}</S>{" \\\n  -d "}<S>{"'{\"model\":\"gds-mock\",\"messages\":[{\"role\":\"user\",\n    \"content\":\"Hallo, ich bin Anna Schmidt. IBAN DE89 3704 0044 0532 0130 00.\"}]}'"}</S></pre>
            <div className="cap">cURL against the offline mock provider. The values are synthetic.</div>
          </div>
        </section>

        <section className="scene wrap" id="engineering" aria-labelledby="eng-h">
          <h2 id="eng-h">Privacy checks <span>in your engineering workflow.</span></h2>
          <div className="notes">
            <div><h3>Privacy API and clients</h3><p>Detect, redact and check routes, with a Python client and a TypeScript client in the repository. Neither is published to a package registry. Redaction cannot be reversed.</p></div>
            <div><h3>Engine comparison</h3><p>Score the detection engines and Microsoft Presidio on the same synthetic documents, including what each one leaks and over-redacts.</p></div>
            <div><h3>Policy quality gate</h3><p>Check a policy against acceptance criteria in the console or in CI. A gate that cannot be evaluated never passes.</p></div>
          </div>
        </section>

        <section className="scene wrap" id="architecture" aria-labelledby="arch-h">
          <h2 id="arch-h">What crosses the boundary, <span>and what never does.</span></h2>
          <p className="sub">The provider receives masked text. The audit store receives metadata. A blocked request reaches neither.</p>
          <div className="diagram reveal" tabIndex={0} dangerouslySetInnerHTML={{ __html: diagram }} />
        </section>

        <section className="scene wrap" id="evidence" aria-labelledby="results-h">
          <h2 id="results-h">Measured results, <span>with their limits.</span></h2>
          <p className="sub">Whole-value leakage on holdout v6, a held-out synthetic sample whose results are recorded in this repository. 1,773 supported personal-data spans in 600 documents. Lower is better. Bars use a 0 to 100% scale. Measured on the v4.0.0-rc.2 release candidate; detection code has changed since and it has not been re-run.</p>
          <div className="chart">
            <Bar name="Standard" note="Compatibility profile" pct="32.26" missed="572" />
            <Bar name="Strict" note="Default in this release" pct="23.24" missed="412" />
            <Bar name="Enhanced" note="Optional model, not offered here" pct="13.65" missed="242" off />
          </div>
          <div className="two">
            <ul>
              <li>The enhanced row needs the optional language model and its packages. This release does not install them, so the enhanced profile is not offered here.</li>
              <li>Development figures on the synthetic_v1 set were used for tuning and are not independent. That dataset is withheld from this release.</li>
              <li>Clean texts: no clean text was blocked in any configuration (0 of 120). Between 11 and 16 of 120 clean texts were flagged, depending on the profile.</li>
              <li>These are synthetic results from one sample. They are not an independent accuracy claim and do not describe other text. Full tables are in docs/holdout-v6-results.md.</li>
            </ul>
            <ul>
              <li>It is not a certification, a legal opinion or a finding of compliance. The evidence it produces is a technical record that a controller may use in its own assessment.</li>
              <li>It does not find every item of personal data. In provider replies, the standard profile does not redact names or places; the default strict profile redacts those it detects. See the threat model in the repository.</li>
              <li>The licence is Apache-2.0, but the owner has not yet confirmed ownership and publication rights. Treat it as pending until then.</li>
              <li>The container image was built and checked on arm64 under Colima only. No image is published.</li>
            </ul>
          </div>
        </section>

        <section className="scene wrap split" aria-labelledby="run-h">
          <div>
            <h2 id="run-h">Run it <span>on your own machine.</span></h2>
            <p className="sub">The gateway listens on 127.0.0.1 by default. It refuses to start unless you set two keys of at least 32 characters each, and they must differ. The project does not distribute the language models. Install them yourself, under their own licences.</p>
          </div>
          <div className="sheet">
            <pre tabIndex={0}>{"export GDS_CLIENT_API_KEY=\"replace-with-a-long-random-value-of-32-plus-characters\"\nexport GDS_ADMIN_API_KEY=\"a-different-long-random-value-of-32-plus-characters\"\npython -m gds"}</pre>
          </div>
        </section>
      </main>

      <footer>
        <div className="wrap foot">
          <div>
            <a className="brand" href="landing.html"><Logo /><span>GDPR Shield</span></a>
            <p className="about">Development build. Synthetic test data only. Nothing on this page is legal advice.</p>
            <p>Static pages built with Next.js. No external assets.</p>
          </div>
          <div><h3>Product</h3><ul><li><a href="demo.html">Restricted demo</a></li><li><a href="index.html#/playground">Privacy Playground</a></li><li><a href="index.html#/policy">Policy Studio</a></li></ul></div>
          <div><h3>Developers</h3><ul><li><a href="index.html#/integrate">Integration guide</a></li><li><a href="index.html#/api">API reference</a></li><li><a href="#architecture">Architecture</a></li></ul></div>
        </div>
      </footer>
    </>
  );
}
