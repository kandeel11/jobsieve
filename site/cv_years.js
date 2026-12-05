// Years of experience from a CV's text, for CVs that never say "N years of experience":
// the date ranges under the Experience heading are added up (overlaps counted once).
// No DOM here, so tests run it with node (tests/test_site_cv_years.py).

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const MONTH = "(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?";
// One end of a range: "Sep 2024", "09/2024", "2024-09" or a bare "2024".
const POINT = `(?:${MONTH}\\s*,?\\s*(\\d{4})|(\\d{1,2})\\s*[/.]\\s*(\\d{4})|(\\d{4})\\s*[/-]\\s*(\\d{1,2})(?!\\d)|(\\d{4}))`;
const NOW_WORDS = "(present|current(?:ly)?|now|today|ongoing|till now|to date)";
const RANGE = new RegExp(`${POINT}\\s*(?:-|–|—|to|until|till)\\s*(?:${POINT}|${NOW_WORDS})`, "gi");

// A heading line: short, and nothing else on it. Work headings open the section that counts;
// any other heading closes it.
const WORK_HEADING = /^(?:work |professional |relevant |employment |career )?(?:experience|employment(?: history)?|work history|career history)(?:\s*(?:&|and)\s*(?:training|internships?|projects))?\s*:?$/i;
const OTHER_HEADING = /^(?:education|academic|projects?|personal projects|skills|technical skills|certifications?|certificates|courses|training|languages|awards|honors|volunteer(?:ing)?|activities|interests|references|publications|summary|profile|about me|objective|contact)\b.{0,25}$/i;

// Words that mark someone at the start: an internship, a training programme, a new graduate.
const JUNIOR_SIGNAL = /\b(intern(?:ship)?|trainee|apprentice(?:ship)?|fresh(?:\s+|-)?graduate|new grad(?:uate)?|graduate|student)\b/i;

// g: the seven groups of one POINT (month name, year | mm, yyyy | yyyy, mm | yyyy).
function point(g, endOfRange) {
  let year;
  let month = null;
  if (g[0]) [year, month] = [Number(g[1]), MONTHS.indexOf(g[0].slice(0, 3).toLowerCase())];
  else if (g[2]) [year, month] = [Number(g[3]), Number(g[2]) - 1];
  else if (g[4]) [year, month] = [Number(g[4]), Number(g[5]) - 1];
  else year = Number(g[6]);
  if (!(year >= 1970 && year <= 2100) || (month !== null && !(month >= 0 && month <= 11))) return null;
  // A bare year: from January, or to the end of December.
  return year * 12 + (month ?? (endOfRange ? 11 : 0));
}

// The lines under a work heading, up to the next heading.
export function workLines(raw) {
  const lines = raw.split(/\n/).map((l) => l.replace(/\s+/g, " ").trim()).filter(Boolean);
  const out = [];
  let inWork = false;
  for (const line of lines) {
    if (line.length <= 40 && WORK_HEADING.test(line)) { inWork = true; continue; }
    if (line.length <= 40 && OTHER_HEADING.test(line)) { inWork = false; continue; }
    if (inWork) out.push(line);
  }
  return out;
}

// Months worked, from the date ranges under the Experience heading, each month counted once.
// null when the CV has no Experience heading or no dates under it.
export function experienceMonths(raw, now = new Date()) {
  const text = workLines(raw).join("\n");
  const nowIndex = now.getFullYear() * 12 + now.getMonth();
  const spans = [];
  for (const m of text.matchAll(RANGE)) {
    const start = point(m.slice(1, 8), false);
    const end = m[15] ? nowIndex : point(m.slice(8, 15), true);
    if (start === null || end === null || end < start || start > nowIndex) continue;
    spans.push([start, Math.min(end, nowIndex)]);
  }
  if (!spans.length) return null;
  spans.sort((a, b) => a[0] - b[0]);
  let months = 0;
  let [from, to] = spans[0];
  for (const [s, e] of spans.slice(1)) {
    if (s > to + 1) { months += to - from + 1; [from, to] = [s, e]; } else to = Math.max(to, e);
  }
  return months + (to - from + 1);
}

// The first word that marks an early-career CV ("Intern", "graduate"), as written, or null.
export function juniorSignal(raw) {
  const m = JUNIOR_SIGNAL.exec(raw);
  return m ? m[1] : null;
}

// What the dates say: months worked, whole years, and the early-career word when the dates
// add up to under 3 years (a senior CV that says "graduate of Cairo University" stays senior).
// null when there are no dates under an Experience heading.
export function fromDates(raw, now = new Date()) {
  const months = experienceMonths(raw, now);
  if (months === null) return null;
  return { months, years: Math.floor(months / 12), juniorWord: months < 36 ? juniorSignal(raw) : null };
}
