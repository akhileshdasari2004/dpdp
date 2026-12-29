import { loadEvaluation, Evaluation } from "./Evaluation";
import { ApiReference, Integration } from "./Docs";
import { Evidence } from "./Evidence";
import { loadOverview, Overview } from "./Overview";
import { Playground } from "./Playground";
import { loadPolicy, Policy } from "./Policy";
import { loadRequests, Requests } from "./Requests";

export const VIEWS = {
  overview: { title: "Overview", group: "Workspace", Body: Overview, load: loadOverview,
    lead: "What the gateway has recorded recently. Metadata only." },
  playground: { title: "Privacy Playground", group: "Workspace", Body: Playground,
    lead: "See exactly what leaves your application. Use synthetic text; analysing sends nothing to a provider." },
  requests: { title: "Request Inspector", group: "Workspace", Body: Requests, load: loadRequests,
    lead: "Metadata for recent requests: route, status, provider, counts and timings. The gateway stores no request text, detected values or provider replies." },
  policy: { title: "Policy Studio", group: "Governance", Body: Policy, load: loadPolicy,
    lead: "The YAML policy decides what happens to each detected type. Saving creates a new version. Later requests use it, and earlier versions stay listed." },
  evidence: { title: "Privacy Evidence", group: "Governance", Body: Evidence,
    lead: "Control-evidence export for a date range, built from metadata-only audit rows. Files are written on the server. This is not a certification or a finding of compliance." },
  evaluation: { title: "Evaluation Lab", group: "Governance", Body: Evaluation, load: loadEvaluation,
    lead: "Runs the synthetic development dataset (withheld from this public release) through the current detector and policy. The dataset was used for tuning, so these figures describe development behaviour only." },
  integrate: { title: "Integration Guide", group: "Developers", Body: Integration,
    lead: "Point an application at the gateway. Personal data is masked before a provider sees it." },
  api: { title: "API Reference", group: "Developers", Body: ApiReference,
    lead: "The gateway accepts OpenAI-style chat requests on one route. Only the routes listed here exist. Any other path returns 404 and is never forwarded." },
};
