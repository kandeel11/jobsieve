// "Exact times" on the setup page: a GitHub token link with the form filled in, and the Apps
// Script (site/apps_script.gs) with the user's values in it. No DOM here, so tests run it with
// node (tests/test_site_exact_times.py). The token never leaves the page.

// Fine-grained tokens start with github_pat_; classic ones (ghp_) work too.
const TOKEN_SHAPE = /^(?:github_pat_[A-Za-z0-9_]{20,}|ghp_[A-Za-z0-9]{30,})$/;

export function looksLikeToken(token) {
  return TOKEN_SHAPE.test(token.trim());
}

// GitHub fills in the new-token form from the URL (docs: "Managing your personal access tokens").
// The repository is the one thing the user still picks: the URL cannot name it.
export function tokenLink(owner) {
  const params = new URLSearchParams({
    name: "jobsieve runs",
    description: "Lets a Google Apps Script start the jobsieve workflow at fixed times.",
    expires_in: "366",
    actions: "write",
  });
  if (owner) params.set("target_name", owner);
  return `https://github.com/settings/personal-access-tokens/new?${params}`;
}

// The script with the user's values. JSON.stringify keeps any quote in a value harmless.
export function fillScript(template, { owner, repo, token, timeZone }) {
  const values = { __OWNER__: owner, __REPO__: repo, __TOKEN__: token.trim(), __TIME_ZONE__: timeZone };
  return template.replace(/"(__(?:OWNER|REPO|TOKEN|TIME_ZONE)__)"/g, (_, key) => JSON.stringify(values[key]));
}

// What the page shows: the four filled-in lines, comments dropped, the token cut to its last
// four characters. Copy gives the whole script with the whole token.
export function scriptSummary(script, token) {
  return maskToken(script, token).split("\n")
    .filter((line) => /^const (?:OWNER|REPO|TOKEN|TIME_ZONE) =/.test(line))
    .map((line) => line.replace(/;\s*\/\/.*$/, ";"))
    .join("\n");
}

// The token cut to its last four characters.
export function maskToken(script, token) {
  const t = token.trim();
  return t ? script.split(JSON.stringify(t)).join(JSON.stringify(`${t.slice(0, 11)}…${t.slice(-4)}`)) : script;
}
