/**
 * Safely read and parse a Fetch Response as JSON without throwing raw
 * SyntaxErrors when an upstream proxy (e.g. Render 502/503) returns HTML.
 */
export async function readJsonResponse(resp, fallbackError = 'Request failed') {
  const text = await resp.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!resp.ok) {
    throw new Error(data?.error || `${fallbackError} (HTTP ${resp.status})`);
  }
  if (data === null) {
    throw new Error(`${fallbackError} (unexpected empty response)`);
  }
  return data;
}
