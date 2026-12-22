/**
 * jobsieve: start your job alert at fixed times.
 *
 * GitHub runs scheduled workflows late, sometimes hours late, and on a quiet repository it
 * skips some. This Google Apps Script runs in Google's cloud under your Google account and
 * asks GitHub to start the jobsieve workflow at the hours below, the same as pressing
 * "Run workflow". Google starts each one within about 15 minutes of its time.
 *
 * The setup page (step 3, "Exact times") fills in the four values below for you. To fill them
 * in by hand, see "Exact times" in the README.
 *
 * Keep this script private: TOKEN can start workflows in your repository. It cannot read your
 * code or your secrets.
 */

const OWNER = "__OWNER__"; // your GitHub user name
const REPO = "__REPO__"; // your repository's name
const TOKEN = "__TOKEN__"; // a fine-grained token: this repository only, Actions read and write
const TIME_ZONE = "__TIME_ZONE__"; // your home country's time zone, e.g. Africa/Cairo

const WORKFLOW = "jobsieve.yml";
const BRANCH = "main";
// Hours to start a run, your time, near minute 17.
const RUN_HOURS = [7, 10, 13, 16, 19, 22];
const RUN_MINUTE = 17;

/** Asks GitHub to start one run. A failure throws, and Google emails you the error. */
function runJobsieve() {
  // A token in Project Settings > Script properties (GITHUB_TOKEN) wins over the one above.
  const token = PropertiesService.getScriptProperties().getProperty("GITHUB_TOKEN") || TOKEN;
  if (!token || token.startsWith("__")) {
    throw new Error("Put your GitHub token in TOKEN at the top of the script.");
  }
  const url = `https://api.github.com/repos/${OWNER}/${REPO}/actions/workflows/${WORKFLOW}/dispatches`;
  const response = UrlFetchApp.fetch(url, {
    method: "post",
    contentType: "application/json",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
    },
    // These replace the scheduled runs, which read Google Jobs on the first run of your day.
    // Said outright, because copies made from v1.0.0 skip it in runs started from outside.
    payload: JSON.stringify({ ref: BRANCH, inputs: { skip_google_jobs: "false" } }),
    muteHttpExceptions: true,
  });
  const code = response.getResponseCode();
  if (code !== 200 && code !== 204) {
    const hint = code === 401 ? " The token is wrong or has expired: make a new one on the setup page."
      : code === 403 || code === 404 ? ` The token cannot start workflows in ${OWNER}/${REPO}: check the repository name, the token's repository and its Actions permission.`
        : "";
    throw new Error(`GitHub answered ${code}.${hint} ${response.getContentText().slice(0, 300)}`);
  }
  console.log(`Started ${WORKFLOW} in ${OWNER}/${REPO} (GitHub answered ${code}).`);
}

/** Run this once: it sets one daily trigger per hour in RUN_HOURS (replacing old ones), then
 *  starts one run so you can see it work in your repository's Actions tab. */
function setup() {
  for (const trigger of ScriptApp.getProjectTriggers()) {
    if (trigger.getHandlerFunction() === "runJobsieve") ScriptApp.deleteTrigger(trigger);
  }
  for (const hour of RUN_HOURS) {
    ScriptApp.newTrigger("runJobsieve")
      .timeBased()
      .everyDays(1)
      .atHour(hour)
      .nearMinute(RUN_MINUTE)
      .inTimezone(TIME_ZONE)
      .create();
  }
  console.log(`${RUN_HOURS.length} daily runs set (${TIME_ZONE}): ${RUN_HOURS.map((h) => `${h}:${RUN_MINUTE}`).join(", ")}.`);
  runJobsieve();
}
