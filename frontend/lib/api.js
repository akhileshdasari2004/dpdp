// The admin key is read from the sidebar field, which is backed by sessionStorage only.
export const MESSAGES = {
  unauthorised: "The admin key was not accepted. Check the key in the sidebar.",
  evaluation_dataset_withheld: "The development evaluation dataset is withheld from this release, so no new run can be recorded in this instance. The Run button is disabled. See docs/benchmark-summary.md for what is withheld and why.",
  forbidden: "That key is for the client API, not the admin console. Use the admin key.",
  invalid_request: "The request was rejected because one or more fields are not valid.",
  invalid_range: "The end date is before the start date.",
  policy_invalid: "The policy was not saved because it could not be read or does not match the policy schema.",
  request_too_large: "The request is larger than the gateway accepts.",
  blocked_by_policy: "The text contains a type the policy blocks. Nothing was forwarded to a provider.",
  detection_unavailable: "Detection is unavailable, so nothing was analysed or forwarded.",
  masking_failed: "Masking failed, so nothing was forwarded to a provider.",
  provider_timeout: "The provider did not answer in time.",
  provider_error: "The provider returned an error.",
  provider_unavailable: "The provider could not be reached. The request was not completed and no reply was returned.",
  model_not_found: "The provider does not have the requested model. Check the model name in the configuration.",
  reply_scan_unavailable: "The provider reply could not be checked, so it was withheld.",
  streaming_not_supported: "Streaming is not supported. Send stream set to false.",
  provider_reply_blocked: "The provider reply contained a blocked type and was withheld.",
  audit_unavailable: "The audit log could not be written, so the request was refused.",
  policy_missing: "No policy is stored. The gateway refuses requests until one is saved.",
  policy_invalid_stored: "The stored policy cannot be read. The gateway refuses requests until it is fixed.",
};

export class ApiError extends Error {
  constructor(code, message, requestId) {
    super(message);
    this.code = code;
    this.requestId = requestId || null;
  }
}
export class KeyMissing extends Error {}

let readKey = () => "";
export function setKeyReader(reader) {
  readKey = reader;
}
export function requireKey() {
  const key = readKey();
  if (!key) throw new KeyMissing("Enter the admin key in the sidebar to load this page.");
  return key;
}
export function isAuthError(error) {
  return error instanceof KeyMissing || error.code === "unauthorised" || error.code === "forbidden";
}

export async function api(method, path, body) {
  const headers = { Authorization: "Bearer " + requireKey() };
  const init = { method: method, headers: headers };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, init);
  } catch (networkError) {
    throw new ApiError("network", "Could not reach the gateway. Check that it is running.");
  }
  let data = null;
  try {
    data = await response.json();
  } catch (parseError) {
    data = null;
  }
  if (!response.ok) {
    const code = data && data.error && data.error.code ? data.error.code : "http_" + response.status;
    let message = MESSAGES[code] || "The request failed (" + code + ").";
    if (code === "policy_invalid" && data.error.reason) message += " Reason: " + data.error.reason + ".";
    const requestId = data && data.error && data.error.request_id ? data.error.request_id : null;
    throw new ApiError(code, message, requestId);
  }
  return data;
}
