// jobsieve setup page. Reads catalog/*.json (the same files the hunter uses), optionally a
// CV PDF (read in the browser with pdf.js, never uploaded), and writes profile.yml.

const PDFJS = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/pdf.min.mjs";
const PDFJS_WORKER = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/pdf.worker.min.mjs";

const I18N = {
  en: {
    skip: "Skip to the setup",
    source: "Source on GitHub",
    heroTitle: "Only the jobs that fit you get through.",
    heroLede: "jobsieve reads a dozen job boards every three hours and emails you the few that match your stack or role, your level and the places you can work from. It runs free in your own GitHub repository.",
    heroCta: "Make my profile",
    inbox: "Your email",
    sieveCaption: "Seven job listings fall onto a sieve. Five are caught with the reason: too senior, another stack, not open to your country, nationals only, another role. Two fall through into your email.",
    setupTitle: "Set up jobsieve",
    s1Title: "Start from your CV",
    optional: "optional",
    dropMain: "Choose your CV (PDF) or drop it here",
    dropNote: "It is read inside this page. Nothing is uploaded.",
    s2Title: "Check your choices",
    stackLabel: "What you do",
    devGroup: "Developer, by stack",
    roleGroup: "Other tech roles",
    levelLabel: "Your level",
    yearsLabel: "Most years a job may ask for",
    homeLabel: "Where you live",
    relocLabel: "Countries you would move to",
    relocHint: "On-site jobs there are sent too, unless they are for nationals or residents only.",
    remoteLabel: "Remote jobs",
    skillsLabel: "Skills to highlight",
    skillsHint: "Jobs that ask for these get extra points.",
    emailLangLabel: "Email language",
    dailyLabel: "Daily note on quiet days",
    dailyHint: "One short email when nothing new was found.",
    moreTitle: "More options",
    extraLabel: "Extra search terms",
    excludeLabel: "Companies to skip",
    commaHint: "Separate them with commas.",
    alsoLabel: "Also accept job titles for",
    s3Title: "Your profile.yml",
    copy: "Copy",
    download: "Download",
    copiedMsg: "Copied",
    s4Title: "Put it in your repository",
    a1Title: "Make your own copy",
    a1Text: "Create a new repository from the template. Choose Private: the jobs you were sent are saved in it.",
    a1Button: "Use this template",
    a2Title: "Your repository's name",
    a2Text: "As it appears on GitHub, owner and name.",
    a3Title: "Add profile.yml",
    a3Text: "GitHub opens a new file with your profile in it. Press Commit changes.",
    a3Button: "Create profile.yml",
    a4Title: "Add your Gmail secrets",
    a4Text: "Turn on 2-Step Verification, create an App Password, then add two secrets: GMAIL_USER (your address) and GMAIL_APP_PASSWORD (the 16 letters).",
    a4TwoStep: "2-Step Verification",
    a4AppPw: "App Passwords",
    a4Button: "Add a secret",
    a5Title: "Run it once",
    a5Text: "On the Actions page press Run workflow. The first email arrives a few minutes later, then every three hours by itself.",
    a5Button: "Open Actions",
    footWarn: "For personal use only. jobsieve reads LinkedIn's public job search without an account, which LinkedIn's User Agreement does not allow. You run it at your own risk.",
    footLicense: "Free and open source under the MIT license.",
    footReadme: "Read the README",
    levels: { junior: "Junior", mid: "Mid", senior: "Senior" },
    langs: { en: "English", ar: "العربية" },
    yearsHint: (n) => `Jobs asking for more than ${n} ${n === 1 ? "year" : "years"} are skipped.`,
    remoteHint: (c) => `Sent only when the ad says it is open to people in ${c}.`,
    repoError: "Write it as owner/name, for example sara-dev/jobsieve.",
    reading: "Reading your CV…",
    foundStack: (s, skills) => `Your CV reads as ${s}${skills ? `, with ${skills}` : ""}.`,
    foundYears: (n) => `It mentions about ${n} ${n === 1 ? "year" : "years"} of experience, so the level is set to match.`,
    foundHome: (c) => `It names ${c}, so that is set as where you live.`,
    foundCheck: "Check the choices below; you can change any of them.",
    foundNothing: "No stack or role from the list was found in this CV. Pick yours below.",
    readFailed: "This file could not be read as a PDF with text. Pick your choices below instead.",
    reasons: { senior: "too senior", stack: "another stack", remote: "not open to you", nationals: "nationals only", role: "another role" },
  },
  ar: {
    skip: "انتقل إلى الإعداد",
    source: "الكود على GitHub",
    heroTitle: "لا يصلك إلا ما يناسبك من وظائف.",
    heroLede: "يقرأ jobsieve أكثر من عشرة مواقع وظائف كل ثلاث ساعات، ويرسل لك بالبريد القليل الذي يناسب تقنيتك أو دورك ومستواك والأماكن التي يمكنك العمل منها. ويعمل مجانًا في مستودع GitHub خاص بك.",
    heroCta: "أنشئ ملفي",
    inbox: "بريدك",
    sieveCaption: "سبعة إعلانات وظائف تسقط على منخل. يُمسك خمسة منها مع السبب: مستوى أعلى، تقنية أخرى، غير متاحة من بلدك، للمواطنين فقط، دور آخر. ويعبر اثنان إلى بريدك.",
    setupTitle: "إعداد jobsieve",
    s1Title: "ابدأ من سيرتك الذاتية",
    optional: "اختياري",
    dropMain: "اختر سيرتك الذاتية (PDF) أو أفلتها هنا",
    dropNote: "تُقرأ داخل هذه الصفحة، ولا يُرفع أي شيء.",
    s2Title: "راجع اختياراتك",
    stackLabel: "مجال عملك",
    devGroup: "مطوّر، حسب التقنية",
    roleGroup: "أدوار تقنية أخرى",
    levelLabel: "مستواك",
    yearsLabel: "أقصى عدد سنوات خبرة تقبله",
    homeLabel: "أين تعيش",
    relocLabel: "بلاد تقبل الانتقال إليها",
    relocHint: "تصلك وظائفها في المكتب أيضًا، ما لم تكن للمواطنين أو المقيمين فقط.",
    remoteLabel: "وظائف عن بُعد",
    skillsLabel: "مهارات تريد إبرازها",
    skillsHint: "الوظائف التي تطلبها تحصل على نقاط إضافية.",
    emailLangLabel: "لغة البريد",
    dailyLabel: "رسالة يومية في الأيام الهادئة",
    dailyHint: "بريد قصير واحد عندما لا يوجد جديد.",
    moreTitle: "خيارات أخرى",
    extraLabel: "كلمات بحث إضافية",
    excludeLabel: "شركات تريد تجاهلها",
    commaHint: "افصل بينها بفواصل.",
    alsoLabel: "اقبل أيضًا عناوين وظائف",
    s3Title: "ملف profile.yml",
    copy: "نسخ",
    download: "تنزيل",
    copiedMsg: "تم النسخ",
    s4Title: "ضعه في مستودعك",
    a1Title: "أنشئ نسختك",
    a1Text: "أنشئ مستودعًا جديدًا من القالب، واختر Private: فيه قائمة الوظائف التي أُرسلت لك.",
    a1Button: "استخدم القالب",
    a2Title: "اسم مستودعك",
    a2Text: "كما يظهر على GitHub: المالك ثم الاسم.",
    a3Title: "أضف profile.yml",
    a3Text: "يفتح GitHub ملفًا جديدًا فيه ملفك. اضغط Commit changes.",
    a3Button: "أنشئ profile.yml",
    a4Title: "أضف أسرار Gmail",
    a4Text: "فعّل التحقق بخطوتين، وأنشئ كلمة مرور تطبيق، ثم أضف سرّين: GMAIL_USER (عنوانك) و GMAIL_APP_PASSWORD (الحروف الستة عشر).",
    a4TwoStep: "التحقق بخطوتين",
    a4AppPw: "كلمات مرور التطبيقات",
    a4Button: "أضف سرًّا",
    a5Title: "شغّله مرة",
    a5Text: "في صفحة Actions اضغط Run workflow. يصل أول بريد بعد دقائق، ثم كل ثلاث ساعات وحده.",
    a5Button: "افتح Actions",
    footWarn: "للاستخدام الشخصي فقط. يقرأ jobsieve بحث الوظائف العام في LinkedIn دون حساب، وهذا لا تسمح به اتفاقية مستخدم LinkedIn. تشغّله على مسؤوليتك.",
    footLicense: "مجاني ومفتوح المصدر بترخيص MIT.",
    footReadme: "اقرأ الشرح",
    levels: { junior: "مبتدئ", mid: "متوسط", senior: "خبير" },
    langs: { en: "English", ar: "العربية" },
    yearsHint: (n) => `تُستبعد الوظائف التي تطلب أكثر من ${n} ${n === 1 ? "سنة" : n === 2 ? "سنتين" : "سنوات"}.`,
    remoteHint: (c) => `تصلك فقط إذا قال الإعلان إنها متاحة لمن يعيش في ${c}.`,
    repoError: "اكتبه بالشكل owner/name، مثل sara-dev/jobsieve.",
    reading: "جارٍ قراءة سيرتك…",
    foundStack: (s, skills) => `سيرتك تخص ${s}${skills ? `، مع ${skills}` : ""}.`,
    foundYears: (n) => `تذكر حوالي ${n} ${n === 1 ? "سنة" : n === 2 ? "سنتين" : "سنوات"} خبرة، فضُبط المستوى على ذلك.`,
    foundHome: (c) => `تذكر ${c}، فاختيرت مكانًا لإقامتك.`,
    foundCheck: "راجع الاختيارات بالأسفل؛ يمكنك تغيير أي منها.",
    foundNothing: "لم نجد في السيرة تقنية أو دورًا من القائمة. اختر مجالك بالأسفل.",
    readFailed: "تعذّرت قراءة هذا الملف كملف PDF فيه نص. اختر اختياراتك بالأسفل.",
    reasons: { senior: "مستوى أعلى", stack: "تقنية أخرى", remote: "غير متاحة لك", nationals: "للمواطنين فقط", role: "دور آخر" },
  },
};

// The hero: listings that fall onto the sieve. Titles stay in English, as on the boards.
const SLIPS = [
  { title: "Senior .NET Architect", place: "Riyadh, Saudi Arabia", why: "senior" },
  { title: "Junior .NET Developer", place: "Cairo, Egypt" },
  { title: "Java Engineer (m/w/d)", place: "Munich, Germany", why: "stack" },
  { title: "C# Developer", place: "Remote, US only", why: "remote" },
  { title: "Backend Developer (.NET)", place: "Dubai, UAE nationals only", why: "nationals" },
  { title: ".NET Full Stack Engineer", place: "Remote, open to EMEA" },
  { title: "QA Automation Engineer", place: "Cairo, Egypt", why: "role" },
];

const state = {
  ui: "en",
  stack: "dotnet",
  level: "junior",
  years: 3,
  home: "EG",
  relocate: new Set(),
  remote: true,
  skills: new Set(),
  emailLang: null, // null: follow the page language
  daily: true,
  extraTerms: "",
  exclude: "",
  also: new Set(),
  repo: "",
  found: null, // what the CV reading found, kept so it can be shown again in the other language
  detected: { skills: new Set() },
};

let catalog = { stacks: {}, countries: {} };
const $ = (id) => document.getElementById(id);
const t = (key) => I18N[state.ui][key];

// ------------------------------------------------------------------ catalog

async function fetchJson(name) {
  for (const base of ["catalog/", "../catalog/"]) {
    try {
      const resp = await fetch(base + name);
      if (resp.ok) return await resp.json();
    } catch (_) { /* try the next place */ }
  }
  throw new Error(`Could not load ${name}`);
}

function regex(pattern) {
  try { return new RegExp(pattern); } catch (_) { return null; }
}

function countryName(code) {
  const c = catalog.countries[code];
  return state.ui === "ar" ? (c.name_ar || c.name) : c.name;
}

function templateRepo() {
  const { hostname, pathname } = window.location;
  if (hostname.endsWith(".github.io")) {
    const owner = hostname.split(".")[0];
    const name = pathname.split("/").filter(Boolean)[0] || "jobsieve";
    return `${owner}/${name}`;
  }
  return "kandeel11/jobsieve";
}

// ------------------------------------------------------------------ form

function radioGroup(container, name, options, current, onChange, className) {
  container.replaceChildren(...options.map(([value, label]) => {
    const wrap = document.createElement("label");
    if (className) wrap.className = className;
    const input = document.createElement("input");
    input.type = "radio";
    input.name = name;
    input.value = value;
    input.checked = value === current;
    input.addEventListener("change", () => onChange(value));
    const span = document.createElement("span");
    span.textContent = label;
    wrap.append(input, span);
    return wrap;
  }));
}

function chipGroup(container, options, selected, onToggle, detected = new Set()) {
  container.replaceChildren(...options.map(([value, label]) => {
    const wrap = document.createElement("label");
    wrap.className = "chip" + (detected.has(value) ? " detected" : "");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = selected.has(value);
    input.addEventListener("change", () => onToggle(value, input.checked));
    const span = document.createElement("span");
    span.textContent = label;
    wrap.append(input, span);
    return wrap;
  }));
}

function toggleIn(set, value, on) {
  if (on) set.add(value); else set.delete(value);
  update();
}

function renderForm() {
  const stacks = Object.entries(catalog.stacks);
  const pick = (v) => {
    state.stack = v;
    state.skills = new Set([...state.detected.skills].filter((s) => skillNames(v).includes(s)));
    state.also.delete(v);
    renderForm();
    update();
  };
  // One radio name across both groups, so the browser keeps a single choice.
  for (const [id, isRole] of [["stackTiles", false], ["roleTiles", true]]) {
    radioGroup($(id), "stack", stacks.filter(([, s]) => s.isRole === isRole).map(([k, s]) => [k, s.label]),
      state.stack, pick, "tile");
  }

  radioGroup($("levelSeg"), "level", Object.entries(t("levels")), state.level, (v) => { state.level = v; update(); });
  radioGroup($("emailLangSeg"), "emailLang", Object.entries(t("langs")), emailLang(), (v) => { state.emailLang = v; update(); });

  const codes = Object.keys(catalog.countries).sort((a, b) => countryName(a).localeCompare(countryName(b), state.ui));
  const home = $("home");
  home.replaceChildren(...codes.map((code) => {
    const opt = document.createElement("option");
    opt.value = code;
    opt.textContent = `${catalog.countries[code].flag} ${countryName(code)}`;
    opt.selected = code === state.home;
    return opt;
  }));

  chipGroup($("relocChips"), codes.filter((c) => c !== state.home).map((c) => [c, `${catalog.countries[c].flag} ${countryName(c)}`]),
    state.relocate, (v, on) => toggleIn(state.relocate, v, on));
  chipGroup($("skillChips"), skillNames(state.stack).map((s) => [s, s]), state.skills,
    (v, on) => toggleIn(state.skills, v, on), state.detected.skills);
  chipGroup($("alsoChips"), stacks.filter(([k]) => k !== state.stack).map(([k, s]) => [k, s.label]), state.also,
    (v, on) => toggleIn(state.also, v, on));
}

function skillNames(stackKey) {
  return (catalog.stacks[stackKey]?.skills || []).map(([name]) => name);
}

function emailLang() {
  return state.emailLang || state.ui;
}

function listFromText(text) {
  return text.split(",").map((s) => s.trim()).filter(Boolean);
}

// ------------------------------------------------------------------ profile.yml

function profileYaml() {
  const list = (items) => `[${items.map((s) => JSON.stringify(s)).join(", ")}]`;
  const codes = (items) => `[${items.join(", ")}]`;
  const order = Object.keys(catalog.countries);
  const relocate = [...state.relocate].filter((c) => c !== state.home).sort((a, b) => order.indexOf(a) - order.indexOf(b));
  const skills = skillNames(state.stack).filter((s) => state.skills.has(s));
  const lines = [
    "# jobsieve profile, made with the setup page.",
    "# Every field is explained in profile.example.yml.",
    "",
    `${catalog.stacks[state.stack]?.isRole ? "role" : "stack"}: ${state.stack}`,
    `level: ${state.level}`,
    `max_years_experience: ${state.years}`,
    `home_country: ${state.home}`,
    `relocate_to: ${codes(relocate)}`,
    `remote: ${state.remote}`,
    `highlight_skills: ${list(skills)}`,
    `email_language: ${emailLang()}`,
    `daily_report: ${state.daily}`,
  ];
  const extra = listFromText(state.extraTerms);
  const exclude = listFromText(state.exclude);
  if (extra.length) lines.push(`extra_search_terms: ${list(extra)}`);
  if (exclude.length) lines.push(`exclude_companies: ${list(exclude)}`);
  if (state.also.size) lines.push(`also_accept_stacks: ${codes([...state.also])}`);
  return lines.join("\n") + "\n";
}

function highlightYaml(text) {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  return text.split("\n").map((line) => {
    if (line.startsWith("#")) return `<span class="c">${esc(line)}</span>`;
    const i = line.indexOf(":");
    if (i < 0) return esc(line);
    return `<span class="k">${esc(line.slice(0, i))}</span>:<span class="v">${esc(line.slice(i + 1))}</span>`;
  }).join("\n");
}

// ------------------------------------------------------------------ links

function parseRepo(value) {
  const cleaned = value.trim().replace(/^https?:\/\/github\.com\//i, "").replace(/\.git$/, "").replace(/\/+$/, "");
  return /^[A-Za-z0-9-]+\/[A-Za-z0-9._-]+$/.test(cleaned) ? cleaned : "";
}

function updateLinks(yaml) {
  const tpl = templateRepo();
  $("templateLink").href = `https://github.com/${tpl}/generate`;
  $("repoLink").href = `https://github.com/${tpl}`;
  $("readmeLink").href = `https://github.com/${tpl}#readme`;

  const repo = parseRepo(state.repo);
  const error = $("repoError");
  error.hidden = !state.repo.trim() || Boolean(repo);
  error.textContent = t("repoError");
  const targets = {
    newFileLink: `https://github.com/${repo}/new/main?filename=profile.yml&value=${encodeURIComponent(yaml)}`,
    secretsLink: `https://github.com/${repo}/settings/secrets/actions/new`,
    actionsLink: `https://github.com/${repo}/actions/workflows/jobsieve.yml`,
  };
  for (const [id, href] of Object.entries(targets)) {
    const link = $(id);
    if (repo) {
      link.href = href;
      link.removeAttribute("aria-disabled");
      link.removeAttribute("tabindex");
    } else {
      link.href = "#";
      link.setAttribute("aria-disabled", "true");
      link.setAttribute("tabindex", "-1");
    }
  }
}

// ------------------------------------------------------------------ everything that follows a change

function update() {
  $("years").value = state.years;
  $("yearsHint").textContent = t("yearsHint")(state.years);
  $("remoteHint").textContent = t("remoteHint")(countryName(state.home));
  const yaml = profileYaml();
  $("yaml").innerHTML = highlightYaml(yaml);
  updateLinks(yaml);
}

function applyLanguage() {
  const ar = state.ui === "ar";
  document.documentElement.lang = state.ui;
  document.documentElement.dir = ar ? "rtl" : "ltr";
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const value = t(el.dataset.i18n);
    if (typeof value === "string") el.textContent = value;
  });
  const toggle = $("langToggle");
  toggle.textContent = ar ? "English" : "العربية";
  toggle.lang = ar ? "en" : "ar";
  renderForm();
  renderFound();
  renderSlipsFinal();
  update();
}

// ------------------------------------------------------------------ reading the CV

async function pdfText(file) {
  const pdfjs = await import(PDFJS);
  pdfjs.GlobalWorkerOptions.workerSrc = PDFJS_WORKER;
  const doc = await pdfjs.getDocument({ data: await file.arrayBuffer() }).promise;
  const pages = [];
  for (let n = 1; n <= Math.min(doc.numPages, 8); n++) {
    const content = await (await doc.getPage(n)).getTextContent();
    pages.push(content.items.map((item) => item.str).join(" "));
  }
  return pages.join("\n");
}

function hasWord(text, word) {
  if (!/^[\x00-\x7f]+$/.test(word)) return text.includes(word);
  const escaped = word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`(?:^|[^a-z0-9])${escaped}(?![a-z0-9])`).test(text);
}

function detect(raw) {
  const text = raw.toLowerCase();
  let best = null;
  for (const [key, stack] of Object.entries(catalog.stacks)) {
    const families = Object.values(stack.families).map(regex).filter((r) => r && r.test(text)).length;
    const words = (stack.title_words || []).filter((w) => hasWord(text, w)).length;
    const score = families * 2 + words;
    if (score > 0 && (!best || score > best.score)) best = { key, score };
  }
  const result = { stack: best?.key || null, skills: [], years: null, home: null };
  if (result.stack) {
    result.skills = catalog.stacks[result.stack].skills.filter(([, p]) => regex(p)?.test(text)).map(([name]) => name);
  }
  const years = [];
  const patterns = [
    /(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b[^.\n]{0,30}?experience/g,
    /experience[^.\n]{0,30}?(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b/g,
  ];
  for (const pattern of patterns) {
    for (const match of text.matchAll(pattern)) {
      const n = Number(match[1]);
      if (n <= 30) years.push(n);
    }
  }
  if (years.length) result.years = Math.max(...years);
  let homeBest = null;
  for (const [code, country] of Object.entries(catalog.countries)) {
    const hits = country.terms.filter((term) => term.length > 3 && hasWord(text, term)).length;
    if (hits && (!homeBest || hits > homeBest.hits)) homeBest = { code, hits };
  }
  result.home = homeBest?.code || null;
  return result;
}

function applyDetection(found) {
  if (found.stack) {
    state.stack = found.stack;
    state.detected.skills = new Set(found.skills);
    state.skills = new Set(found.skills);
    state.also.delete(found.stack);
  }
  if (found.years !== null) {
    state.level = found.years < 2 ? "junior" : found.years < 5 ? "mid" : "senior";
    state.years = Math.min(30, Math.max(2, found.years + 2));
  }
  if (found.home) {
    state.home = found.home;
    state.relocate.delete(found.home);
  }
}

function renderFound() {
  const box = $("found");
  const f = state.found;
  if (!f) { box.hidden = true; return; }
  box.hidden = false;
  box.classList.toggle("error", f.kind !== "ok");
  if (f.kind === "reading") { box.replaceChildren(para(t("reading"))); return; }
  if (f.kind === "failed") { box.replaceChildren(para(t("readFailed"))); return; }
  if (!f.stack) { box.replaceChildren(para(t("foundNothing"))); return; }
  const lines = [t("foundStack")(catalog.stacks[f.stack].label, f.skills.slice(0, 4).join(", "))];
  if (f.years !== null) lines.push(t("foundYears")(f.years));
  if (f.home) lines.push(t("foundHome")(countryName(f.home)));
  lines.push(t("foundCheck"));
  box.replaceChildren(...lines.map(para));
}

function para(text) {
  const p = document.createElement("p");
  p.textContent = text;
  return p;
}

async function readCv(file) {
  if (!file) return;
  state.found = { kind: "reading" };
  renderFound();
  try {
    const text = await pdfText(file);
    if (text.replace(/\s/g, "").length < 40) throw new Error("no text");
    const found = detect(text);
    state.found = { kind: "ok", ...found };
    applyDetection(found);
  } catch (err) {
    console.warn("CV not read:", err);
    state.found = { kind: "failed" };
  }
  renderForm();
  renderFound();
  update();
}

// ------------------------------------------------------------------ the hero sieve

function slipElement(slip) {
  const li = document.createElement("div");
  li.className = "slip";
  const title = document.createElement("span");
  title.className = "slip-title";
  title.textContent = slip.title;
  const place = document.createElement("span");
  place.className = "slip-place";
  place.textContent = slip.place;
  const why = document.createElement("span");
  why.className = "slip-why";
  why.dataset.why = slip.why || "";
  why.textContent = slip.why ? t("reasons")[slip.why] : "";
  li.append(title, place, why);
  return li;
}

function inboxItem(slip) {
  const li = document.createElement("li");
  li.innerHTML = '<span class="slip-title"></span><span class="slip-place"></span>';
  li.children[0].textContent = slip.title;
  li.children[1].textContent = slip.place;
  return li;
}

let animating = false;

function renderSlipsFinal() {
  if (animating) {
    document.querySelectorAll(".slip-why").forEach((el) => {
      el.textContent = el.dataset.why ? t("reasons")[el.dataset.why] : "";
    });
    return;
  }
  $("slips").replaceChildren(...SLIPS.map((slip) => {
    const el = slipElement(slip);
    el.classList.add(slip.why ? "caught" : "through");
    return el;
  }));
  $("inbox").replaceChildren(...SLIPS.filter((s) => !s.why).map((s) => {
    const li = inboxItem(s);
    li.style.animation = "none";
    return li;
  }));
}

function runSieve() {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    renderSlipsFinal();
    return;
  }
  animating = true;
  const top = $("slips");
  const inbox = $("inbox");
  const elements = SLIPS.map(slipElement);
  top.replaceChildren(...elements);
  inbox.replaceChildren();
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  (async () => {
    await wait(700);
    for (let i = 0; i < SLIPS.length; i++) {
      const el = elements[i];
      el.classList.add("testing");
      await wait(380);
      el.classList.remove("testing");
      if (SLIPS[i].why) {
        el.classList.add("caught");
      } else {
        el.classList.add("through");
        await wait(650);
        inbox.append(inboxItem(SLIPS[i]));
      }
      await wait(260);
    }
    animating = false;
  })();
}

// ------------------------------------------------------------------ start

function bindInputs() {
  $("home").addEventListener("change", (e) => {
    state.home = e.target.value;
    state.relocate.delete(state.home);
    renderForm();
    update();
  });
  $("years").addEventListener("input", (e) => {
    const n = Number.parseInt(e.target.value, 10);
    if (!Number.isNaN(n)) { state.years = Math.min(30, Math.max(0, n)); update(); }
  });
  document.querySelectorAll(".stepper button").forEach((b) => b.addEventListener("click", () => {
    state.years = Math.min(30, Math.max(0, state.years + Number(b.dataset.step)));
    update();
  }));
  $("remote").addEventListener("change", (e) => { state.remote = e.target.checked; update(); });
  $("daily").addEventListener("change", (e) => { state.daily = e.target.checked; update(); });
  $("extraTerms").addEventListener("input", (e) => { state.extraTerms = e.target.value; update(); });
  $("excludeCompanies").addEventListener("input", (e) => { state.exclude = e.target.value; update(); });
  $("repo").addEventListener("input", (e) => { state.repo = e.target.value; update(); });

  $("cvFile").addEventListener("change", (e) => readCv(e.target.files[0]));
  const drop = $("drop");
  ["dragenter", "dragover"].forEach((type) => drop.addEventListener(type, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((type) => drop.addEventListener(type, () => drop.classList.remove("over")));
  drop.addEventListener("drop", (e) => { e.preventDefault(); readCv(e.dataTransfer.files[0]); });

  $("langToggle").addEventListener("click", () => {
    state.ui = state.ui === "ar" ? "en" : "ar";
    try { localStorage.setItem("jobsieve-ui", state.ui); } catch (_) { /* private mode */ }
    applyLanguage();
  });

  $("copyBtn").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(profileYaml());
      $("copied").textContent = t("copiedMsg");
      setTimeout(() => { $("copied").textContent = ""; }, 2000);
    } catch (_) { /* clipboard blocked: the text can still be selected by hand */ }
  });
  $("downloadBtn").addEventListener("click", () => {
    const url = URL.createObjectURL(new Blob([profileYaml()], { type: "text/yaml" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "profile.yml";
    a.click();
    URL.revokeObjectURL(url);
  });
}

async function start() {
  let saved = null;
  try { saved = localStorage.getItem("jobsieve-ui"); } catch (_) { /* private mode */ }
  state.ui = saved || ((navigator.language || "").toLowerCase().startsWith("ar") ? "ar" : "en");
  const [stacks, roles, countries] = await Promise.all(
    [fetchJson("stacks.json"), fetchJson("roles.json"), fetchJson("countries.json")]);
  for (const role of Object.values(roles)) role.isRole = true;
  for (const stack of Object.values(stacks)) stack.isRole = false;
  catalog = { stacks: { ...stacks, ...roles }, countries };
  bindInputs();
  applyLanguage();
  runSieve();
}

start().catch((err) => {
  console.error(err);
  const box = $("found");
  box.hidden = false;
  box.classList.add("error");
  box.textContent = "The catalog could not be loaded. Reload the page.";
});
