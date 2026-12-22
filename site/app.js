// jobsieve setup page. Reads catalog/*.json (the same files the hunter uses), optionally a
// CV PDF (read in the browser with pdf.js, never uploaded), and writes profile.yml.

import { fromDates } from "./cv_years.js";
import { CHANNELS, chosen, looksLikeBotToken, notifyLine, readUpdates, updatesUrl } from "./channels.js";
import { fillScript, looksLikeToken, scriptSummary, tokenLink } from "./exact_times.js";

const PDFJS = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/pdf.min.mjs";
const PDFJS_WORKER = "https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/pdf.worker.min.mjs";

const I18N = {
  en: {
    skip: "Skip to the setup",
    source: "Source on GitHub",
    heroTitle: "Only the jobs that fit you get through.",
    heroLede: "Every day, jobsieve reads a dozen job boards and sends you the few that match your stack or role, your level and the places you can work from: by email, on Telegram or on Discord. It runs free in your own GitHub repository.",
    heroCta: "Make my profile",
    inbox: "Your email",
    sieveCaption: "Seven job listings fall onto a sieve. Five are caught with the reason: too senior, another stack, not open to your country, nationals only, another role. Two fall through into your email.",
    setupTitle: "Set up jobsieve",
    s1Title: "How do you want to start?",
    pathCvTitle: "Read my CV",
    pathCvText: "Choose a PDF and the choices are filled in from it. You check them after.",
    pathManualTitle: "Fill it in myself",
    pathManualText: "Pick each choice by hand. It takes about a minute.",
    dropMain: "Choose your CV (PDF) or drop it here",
    dropNote: "It is read inside this page. Nothing is uploaded.",
    s2Title: "Check your choices",
    groupWork: "Your work",
    groupPlace: "Where you can work",
    groupEmail: "How it reaches you",
    notifyLabel: "Where your jobs are sent",
    notifyHint: "Pick one or more. Step 3 shows how to set up each one.",
    notifyKeep: "Keep at least one.",
    channelNames: { email: "Email", telegram: "Telegram", discord: "Discord" },
    channelTexts: {
      email: "The full digest in your Gmail inbox.",
      telegram: "A message from a bot you make in a minute.",
      discord: "A message in a channel of your own server.",
    },
    fromCv: "from your CV",
    stackLabel: "What you do",
    devGroup: "Developer, by stack",
    roleGroup: "Other tech roles",
    levelLabel: "Your level",
    yearsLabel: "Most years a job may ask for",
    homeLabel: "Where you live",
    relocLabel: "Would you move to another country for a job?",
    relocHint: "Pick the countries. On-site jobs there are sent too, unless they are for nationals or residents only.",
    yesNo: { yes: "Yes", no: "No" },
    fewerYears: "Fewer years",
    moreYears: "More years",
    remoteLabel: "Remote jobs",
    skillsLabel: "Skills to highlight",
    skillsHint: "Jobs that ask for these get extra points.",
    emailLangLabel: "Language of the messages",
    dailyLabel: "Daily note on quiet days",
    dailyHint: "One short message when nothing new was found.",
    linkedinLabel: "Also search LinkedIn",
    linkedinHint: "Off by default: automated access to LinkedIn is against its User Agreement. Turn it on at your own risk.",
    groupSites: "Sites that block jobsieve",
    sitesHint: "Indeed, Bayt, Tanqeeb, Wuzzuf and Glassdoor refuse jobsieve's requests. Their jobs can still reach you in these two ways. Use both to get more jobs: step 3 shows how to set up each one.",
    googleLabel: "Google Jobs",
    googleHint: "Google lists jobs from these sites and many others. jobsieve reads it once a day, with a free key you make.",
    inboxLabel: "Job alerts from your inbox",
    inboxHint: "These sites email job alerts to whoever signs up. jobsieve reads those alerts in your Gmail: only mail from these five sites, and nothing is marked as read.",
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
    a4Text: "Turn on 2-Step Verification, then create an App Password. Then add these two secrets to your repository, one at a time.",
    a4Inbox: "jobsieve also reads your job alerts with these two secrets, so you need them even if your jobs come on Telegram or Discord.",
    a4TwoStep: "2-Step Verification",
    a4AppPw: "App Passwords",
    a4Button: "Add a secret",
    a5Title: "Run it once",
    a5Text: "On the Actions page press Run workflow. The first message arrives a few minutes later and covers the last 7 days. After that it checks by itself every day.",
    a5Updates: "Once a week your copy installs jobsieve's latest release by itself, and the new code runs with your secrets.",
    a5UpdatesLink: "How to decide yourself",
    a5Button: "Open Actions",
    footWarn: "For personal use only. LinkedIn is off unless you turn it on in More options: reading it without an account is against LinkedIn's User Agreement, so you run it at your own risk.",
    footLicense: "Free and open source under the MIT license.",
    footReadme: "Read the README",
    previewNote: "Step 3 puts this file in your repository for you. Download keeps a copy.",
    needs: (items) => `You need a free GitHub account${items.length > 1 ? `, ${items.slice(0, -1).join(", ")} and ${items.at(-1)}` : ` and ${items[0]}`}.`,
    needItems: { email: "a Gmail address", telegram: "the Telegram app", discord: "a Discord server where you manage a channel", google: "a free RapidAPI account" },
    needsEmailNote: "The emails are sent to that Gmail address.",
    needsInboxNote: "jobsieve reads the job alerts in that Gmail.",
    tgTitle: "Make your Telegram bot",
    tg1: "In Telegram, open @BotFather and send /newbot. Choose a name, then a username that ends in bot. BotFather replies with the bot's token.",
    tg2: "Open your new bot and press Start. A bot cannot write to you before you write to it.",
    tgBotFather: "Open @BotFather",
    tgTokenLabel: "Paste the token to find your chat ID",
    tgTokenText: "It goes from this page straight to Telegram and nowhere else, and it is not saved.",
    tgFind: "Find my chat ID",
    tgFinding: "Asking Telegram…",
    tgTokenError: "This is not a bot token. It looks like 123456789:AAH… and comes from @BotFather.",
    tgNone: "Telegram has no message for this bot yet. Open the bot, press Start (or send it any word), then try again.",
    tgBadToken: "Telegram does not know this token. Copy it again from @BotFather.",
    tgTaken: "Another program already reads this bot's messages, so they cannot be read here. Make a new bot for jobsieve.",
    tgFailed: "Telegram could not be reached from this page. Check your connection and try again.",
    tgFound: (n) => (n === 1 ? "Your chat ID:" : "The chats this bot has heard from. Pick the one to write to:"),
    tgChatKinds: { private: "you", group: "a group", supergroup: "a group", channel: "a channel" },
    copyChat: (id) => `Copy the chat ID ${id}`,
    secretTgToken: "the token from @BotFather",
    secretTgChat: "your chat ID, a number",
    dcTitle: "Make a Discord webhook",
    dc1: "In a server you manage, open the channel's settings, then Integrations, then Webhooks. Create a webhook and copy its URL.",
    dc2: "Whoever has this address can post in that channel, so treat it like a password. It goes only into your repository's secret.",
    secretDc: "the webhook URL you copied",
    gjTitle: "Add Google Jobs",
    gj1: "jobsieve reads Google Jobs through JSearch, a service on RapidAPI. Make a free RapidAPI account and choose JSearch's Basic plan: $0, no card, 200 requests a month. jobsieve uses at most 3 a day.",
    gj2: "Then open JSearch's playground. Your key is in the code example there, as the value of X-RapidAPI-Key. Copy it.",
    gjPlan: "JSearch's free plan",
    gjKey: "JSearch's playground",
    secretGoogle: "your RapidAPI key",
    alTitle: "Sign up for job alerts",
    al1: "On each site that covers your country, search for the job you want and turn on its email alert, with the Gmail address you use for jobsieve.",
    al2: "Search for your stack or role by name. An alert has no description, so jobsieve sends you only the jobs whose title names it.",
    linksWait: "The buttons below open once your repository's name is written above.",
    linksWaitStack: "Pick what you do in step 2 first.",
    secretUser: "your Gmail address",
    secretPw: "the 16-letter App Password, without spaces",
    copyName: (name) => `Copy ${name}`,
    helpTitle: "Nothing after ten minutes?",
    help1: "Open Actions and then the latest run. A red run names the step that failed.",
    helpTg: "Telegram: open your bot and press Start. Check that TELEGRAM_CHAT_ID holds the number and TELEGRAM_BOT_TOKEN the whole token.",
    helpDc: "Discord: a deleted webhook stops working. Make a new one and put its URL in the DISCORD_WEBHOOK_URL secret.",
    help2: "Look in Spam, and mark the first email as not spam.",
    help3: "Changed your Google password? That cancels every App Password. Create a new one and put it in the GMAIL_APP_PASSWORD secret again.",
    exactTitle: "Optional: start it at exact times",
    exactIntro: "GitHub starts scheduled runs late, sometimes hours late. A free Google Apps Script in your Google account can start them on time instead: at 7:17, 10:17, 13:17, 16:17, 19:17 and 22:17 your time. It takes about three minutes, with no server to run.",
    e1Title: "Make a token for it",
    e1Text: "The form opens filled in. Under Repository access, choose Only select repositories and pick your jobsieve repository. Then press Generate token and copy it.",
    e1Button: "Create the token",
    e2Title: "Paste the token here",
    e2Text: "It stays on this page: it is not saved or sent anywhere. Your script is written with it.",
    e2Button: "Copy the script",
    scriptCopyFailed: "The browser blocked copying. Press the button again, or allow the clipboard for this page.",
    tokenShow: "Show",
    tokenHide: "Hide",
    tokenError: "This is not a GitHub token. A new one starts with github_pat_.",
    scriptWaitRepo: "Write your repository's name in step b first.",
    scriptWaitToken: "Paste the token to write your script.",
    scriptReady: (zone) => `Your script is ready, for ${zone} time, with these values in it. The token is shortened here; Copy gives the whole script with all of it.`,
    scriptSource: "Read the whole script",
    e3Title: "Start it from Google",
    e3Text: "In the new script, replace what is there with yours and save. Choose setup next to Debug, then press Run.",
    e3Allow: "Google asks for permission and says the app is not verified, because the script is yours and not published: press Advanced, then Go to, then Allow. A run then starts in your Actions tab.",
    e3Button: "Open Apps Script",
    startOver: "Start over",
    noStackSkills: "Pick what you do above and its skills show here.",
    detectedHint: "The dot marks skills found in your CV.",
    relocNone: "Pick at least one country, or choose No.",
    gulfGroup: "Gulf",
    menaGroup: "Middle East and North Africa",
    otherGroup: "Everywhere else",
    allGulf: "All Gulf countries",
    dropMainTouch: "Choose your CV (PDF)",
    cvRead: (name) => `${name} was read.`,
    chooseAnother: "Choose another file",
    phaseManual: "Step 2 is below.",
    phaseCv: "Choose your CV below.",
    copyFailed: "Copying was blocked. The text is selected: press Ctrl+C.",
    foundMore: (n) => ` and ${n} more`,
    levels: { junior: "Junior", mid: "Mid", senior: "Senior" },
    langs: { en: "English", ar: "العربية" },
    yearsHint: (n) => `Jobs asking for more than ${n} ${n === 1 ? "year" : "years"} are skipped.`,
    yearsLow: (level, min) => `${level} jobs usually ask for ${min} years or more, so most of them will be skipped.`,
    yearsFix: (n) => `Set it to ${n}`,
    remoteHint: (c) => `Sent only when the ad says it is open to people in ${c}.`,
    repoError: "Write it as owner/name, for example sara-dev/jobsieve.",
    reading: "Reading your CV…",
    foundStack: (s, skills) => `Your CV reads as ${s}${skills ? `, with ${skills}` : ""}.`,
    foundYears: (n, quote) => `It says “${quote}”, so the level is set to match.`,
    foundDates: (n) => `Your experience dates add up to ${enAbout(n)}, so the level is set to match.`,
    foundDatesJunior: (n, word) => `Your experience dates add up to ${enAbout(n)} and it says “${word}”, so the level is set to Junior.`,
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
    heroLede: "يقرأ jobsieve كل يوم أكثر من عشرة مواقع وظائف، ويرسل لك القليل الذي يناسب تقنيتك أو دورك ومستواك والأماكن التي يمكنك العمل منها: بالبريد أو على Telegram أو على Discord. ويعمل مجانًا في مستودع GitHub خاص بك.",
    heroCta: "أنشئ ملفي",
    inbox: "بريدك",
    sieveCaption: "سبعة إعلانات وظائف تسقط على منخل. يُمسك خمسة منها مع السبب: مستوى أعلى، تقنية أخرى، غير متاحة من بلدك، للمواطنين فقط، دور آخر. ويعبر اثنان إلى بريدك.",
    setupTitle: "إعداد jobsieve",
    s1Title: "كيف تريد أن تبدأ؟",
    pathCvTitle: "اقرأ سيرتي الذاتية",
    pathCvText: "اختر ملف PDF فتُملأ الاختيارات منه، ثم تراجعها أنت.",
    pathManualTitle: "سأملؤها بنفسي",
    pathManualText: "اختر كل شيء بيدك. يأخذ دقيقة تقريبًا.",
    dropMain: "اختر سيرتك الذاتية (PDF) أو أفلتها هنا",
    dropNote: "تُقرأ داخل هذه الصفحة، ولا يُرفع أي شيء.",
    s2Title: "راجع اختياراتك",
    groupWork: "عملك",
    groupPlace: "أين يمكنك العمل",
    groupEmail: "كيف تصلك الوظائف",
    notifyLabel: "أين تُرسل وظائفك",
    notifyHint: "اختر وسيلة أو أكثر. الخطوة 3 تشرح إعداد كل واحدة.",
    notifyKeep: "أبقِ وسيلة واحدة على الأقل.",
    channelNames: { email: "البريد", telegram: "Telegram", discord: "Discord" },
    channelTexts: {
      email: "الرسالة الكاملة في بريدك على Gmail.",
      telegram: "رسالة من بوت تصنعه في دقيقة.",
      discord: "رسالة في قناة من خادمك.",
    },
    fromCv: "من سيرتك",
    stackLabel: "مجال عملك",
    devGroup: "مطوّر، حسب التقنية",
    roleGroup: "أدوار تقنية أخرى",
    levelLabel: "مستواك",
    yearsLabel: "أقصى عدد سنوات خبرة تقبله",
    homeLabel: "أين تعيش",
    relocLabel: "هل تقبل الانتقال إلى بلد آخر من أجل وظيفة؟",
    relocHint: "اختر البلاد. تصلك وظائفها في المكتب أيضًا، ما لم تكن للمواطنين أو المقيمين فقط.",
    yesNo: { yes: "نعم", no: "لا" },
    fewerYears: "سنوات أقل",
    moreYears: "سنوات أكثر",
    remoteLabel: "وظائف عن بُعد",
    skillsLabel: "مهارات تريد إبرازها",
    skillsHint: "الوظائف التي تطلبها تحصل على نقاط إضافية.",
    emailLangLabel: "لغة الرسائل",
    dailyLabel: "رسالة يومية في الأيام الهادئة",
    dailyHint: "رسالة قصيرة واحدة عندما لا يوجد جديد.",
    linkedinLabel: "ابحث في LinkedIn أيضًا",
    linkedinHint: "مغلق في البداية: الوصول الآلي إلى LinkedIn مخالف لاتفاقية المستخدم الخاصة به. فعّله على مسؤوليتك.",
    groupSites: "مواقع تحجب jobsieve",
    sitesHint: "ترفض Indeed وBayt وTanqeeb وWuzzuf وGlassdoor طلبات jobsieve، لكن وظائفها يمكن أن تصلك بهاتين الطريقتين. استخدمهما معًا لتصلك وظائف أكثر. الخطوة 3 تشرح إعداد كل واحدة.",
    googleLabel: "Google Jobs",
    googleHint: "يعرض Google وظائف هذه المواقع ومواقع أخرى كثيرة. يقرؤه jobsieve مرة في اليوم، بمفتاح مجاني تنشئه أنت.",
    inboxLabel: "تنبيهات الوظائف من بريدك",
    inboxHint: "ترسل هذه المواقع تنبيهات الوظائف بالبريد لمن يشترك فيها. يقرأ jobsieve هذه التنبيهات في Gmail: رسائل هذه المواقع الخمسة فقط، ولا يعلّم أي رسالة كمقروءة.",
    moreTitle: "خيارات أخرى",
    extraLabel: "كلمات بحث إضافية",
    excludeLabel: "شركات تريد تجاهلها",
    commaHint: "افصل بينها بفواصل.",
    alsoLabel: "اقبل أيضًا عناوين وظائف",
    s3Title: "ملفك profile.yml",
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
    a4Text: "فعّل التحقق بخطوتين، ثم أنشئ كلمة مرور تطبيق. بعدها أضف هذين السرّين إلى مستودعك، واحدًا تلو الآخر.",
    a4Inbox: "بهذين السرّين يقرأ jobsieve أيضًا تنبيهات الوظائف، لذا تحتاجهما حتى لو كانت وظائفك تصلك على Telegram أو Discord.",
    a4TwoStep: "التحقق بخطوتين",
    a4AppPw: "كلمات مرور التطبيقات",
    a4Button: "أضف سرًّا",
    a5Title: "شغّله مرة",
    a5Text: "في صفحة Actions اضغط Run workflow. تصل أول رسالة بعد دقائق وتغطي آخر 7 أيام، وبعدها يتابع وحده كل يوم.",
    a5Updates: "مرة في الأسبوع تثبّت نسختك آخر إصدار من jobsieve وحدها، ويعمل الكود الجديد بأسرارك.",
    a5UpdatesLink: "كيف تقرر بنفسك",
    a5Button: "افتح Actions",
    footWarn: "للاستخدام الشخصي فقط. LinkedIn مغلق ما لم تفعّله من خيارات أخرى: قراءته دون حساب مخالفة لاتفاقية مستخدم LinkedIn، فتشغّله على مسؤوليتك.",
    footLicense: "مجاني ومفتوح المصدر بترخيص MIT.",
    footReadme: "اقرأ الشرح",
    previewNote: "الخطوة 3 تضع هذا الملف في مستودعك بدلًا منك. التنزيل يحفظ نسخة عندك.",
    needs: (items) => `تحتاج حسابًا مجانيًا على GitHub ${items.map((item) => `و${item}`).join(" ")}.`,
    needItems: { email: "عنوان Gmail", telegram: "تطبيق Telegram", discord: "خادم Discord تدير فيه قناة", google: "حسابًا مجانيًا على RapidAPI" },
    needsEmailNote: "تصلك رسائل البريد على عنوان Gmail هذا.",
    needsInboxNote: "ويقرأ jobsieve تنبيهات الوظائف في Gmail هذا.",
    tgTitle: "اصنع بوت Telegram خاصًّا بك",
    tg1: "في Telegram افتح \u200e@BotFather وأرسل \u200e/newbot. اختر اسمًا، ثم اسم مستخدم ينتهي بـ bot. يرد BotFather برمز البوت (token).",
    tg2: "افتح البوت الجديد واضغط Start. لا يستطيع البوت أن يراسلك قبل أن تراسله أنت.",
    tgBotFather: "افتح \u200e@BotFather",
    tgTokenLabel: "الصق الرمز لمعرفة رقم محادثتك (chat ID)",
    tgTokenText: "يذهب من هذه الصفحة إلى Telegram مباشرة ولا يذهب إلى أي مكان آخر، ولا يُحفظ.",
    tgFind: "اعثر على رقم محادثتي",
    tgFinding: "جارٍ سؤال Telegram…",
    tgTokenError: "هذا ليس رمز بوت. شكله \u2066123456789:AAH…\u2069 ويأتي من \u200e@BotFather.",
    tgNone: "لا توجد رسالة لهذا البوت بعد. افتح البوت واضغط Start (أو أرسل له أي كلمة)، ثم حاول مرة أخرى.",
    tgBadToken: "لا يعرف Telegram هذا الرمز. انسخه مرة أخرى من \u200e@BotFather.",
    tgTaken: "برنامج آخر يقرأ رسائل هذا البوت، فلا يمكن قراءتها هنا. اصنع بوتًا جديدًا لـ jobsieve.",
    tgFailed: "تعذّر الوصول إلى Telegram من هذه الصفحة. تحقق من اتصالك ثم حاول مرة أخرى.",
    tgFound: (n) => (n === 1 ? "رقم محادثتك:" : "المحادثات التي وصلت البوت منها رسالة. اختر التي يكتب فيها:"),
    tgChatKinds: { private: "أنت", group: "مجموعة", supergroup: "مجموعة", channel: "قناة" },
    copyChat: (id) => `انسخ رقم المحادثة \u2066${id}\u2069`,
    secretTgToken: "الرمز الذي أعطاك إياه \u200e@BotFather",
    secretTgChat: "رقم محادثتك",
    dcTitle: "أنشئ Webhook في Discord",
    dc1: "في خادم تديره، افتح إعدادات القناة، ثم Integrations، ثم Webhooks. أنشئ Webhook وانسخ عنوانه (URL).",
    dc2: "من يملك هذا العنوان يستطيع النشر في تلك القناة، فعامله ككلمة مرور. مكانه الوحيد سرّ في مستودعك.",
    secretDc: "عنوان الـ Webhook الذي نسخته",
    gjTitle: "أضف Google Jobs",
    gj1: "يقرأ jobsieve وظائف Google من خلال JSearch، وهي خدمة على RapidAPI. أنشئ حسابًا مجانيًا على RapidAPI واختر خطة Basic من JSearch: مجانية ودون بطاقة، وفيها 200 طلب في الشهر. يستخدم jobsieve ثلاثة طلبات في اليوم على الأكثر.",
    gj2: "بعدها افتح صفحة التجربة (playground) في JSearch. مفتاحك في مثال الكود هناك، وهو قيمة X-RapidAPI-Key. انسخه.",
    gjPlan: "خطة JSearch المجانية",
    gjKey: "صفحة التجربة في JSearch",
    secretGoogle: "مفتاح RapidAPI الخاص بك",
    alTitle: "اشترك في تنبيهات الوظائف",
    al1: "في كل موقع يغطي بلدك، ابحث عن الوظيفة التي تريدها وفعّل تنبيهها بالبريد، بعنوان Gmail الذي تستخدمه مع jobsieve.",
    al2: "ابحث باسم تقنيتك أو دورك. ليس في التنبيه وصف للوظيفة، لذلك لا يرسل إليك jobsieve إلا الوظائف التي يذكرها عنوانها.",
    linksWait: "تعمل الأزرار التالية بعد كتابة اسم مستودعك بالأعلى.",
    linksWaitStack: "اختر مجال عملك في الخطوة 2 أولًا.",
    secretUser: "عنوان Gmail الخاص بك",
    secretPw: "كلمة مرور التطبيق ذات الستة عشر حرفًا، دون مسافات",
    copyName: (name) => `انسخ ${name}`,
    helpTitle: "لم يصلك شيء بعد عشر دقائق؟",
    help1: "افتح Actions ثم آخر تشغيل. التشغيل الأحمر يذكر الخطوة التي فشلت.",
    helpTg: "Telegram: افتح البوت واضغط Start. وتأكد أن سر TELEGRAM_CHAT_ID فيه الرقم، وأن سر TELEGRAM_BOT_TOKEN فيه الرمز كاملًا.",
    helpDc: "Discord: الـ Webhook المحذوف يتوقف عن العمل. أنشئ واحدًا جديدًا وضع عنوانه في سر DISCORD_WEBHOOK_URL.",
    help2: "انظر في الرسائل غير المرغوب فيها (Spam)، وعلّم أول رسالة بأنها ليست كذلك.",
    help3: "غيّرت كلمة مرور Google؟ هذا يلغي كل كلمات مرور التطبيقات. أنشئ واحدة جديدة وضعها في سر GMAIL_APP_PASSWORD من جديد.",
    exactTitle: "اختياري: شغّله في مواعيد مضبوطة",
    exactIntro: "يبدأ GitHub التشغيل المجدول متأخرًا، وأحيانًا بساعات. يمكن لسكربت مجاني من Google Apps Script في حسابك على Google أن يبدأه في موعده، بتوقيتك في الساعات: \u20667:17, 10:17, 13:17, 16:17, 19:17, 22:17\u2069. يستغرق ذلك نحو ثلاث دقائق، ولا يحتاج إلى خادم.",
    e1Title: "أنشئ رمزًا له",
    e1Text: "يُفتح النموذج مملوءًا. في Repository access اختر Only select repositories ثم اختر مستودع jobsieve الخاص بك. بعدها اضغط Generate token وانسخ الرمز.",
    e1Button: "أنشئ الرمز",
    e2Title: "الصق الرمز هنا",
    e2Text: "يبقى في هذه الصفحة: لا يُحفظ ولا يُرسل إلى أي مكان. يُكتب به السكربت الخاص بك.",
    e2Button: "انسخ السكربت",
    scriptCopyFailed: "منع المتصفح النسخ. اضغط الزر مرة أخرى، أو اسمح لهذه الصفحة باستخدام الحافظة.",
    tokenShow: "إظهار",
    tokenHide: "إخفاء",
    tokenError: "هذا ليس رمز GitHub. الرمز الجديد يبدأ بـ github_pat_.",
    scriptWaitRepo: "اكتب اسم مستودعك في الخطوة ب أولًا.",
    scriptWaitToken: "الصق الرمز ليُكتب السكربت الخاص بك.",
    scriptReady: (zone) => `سكربتك جاهز، بتوقيت \u2066${zone}\u2069، وفيه هذه القيم. الرمز مختصر هنا، والنسخ يأخذ السكربت كله والرمز كاملًا.`,
    scriptSource: "اقرأ السكربت كاملًا",
    e3Title: "ابدأه من Google",
    e3Text: "في السكربت الجديد ضع سكربتك مكان ما فيه واحفظه. اختر setup بجوار Debug ثم اضغط Run.",
    e3Allow: "يطلب Google الإذن ويقول إن التطبيق غير موثَّق، لأن السكربت لك وغير منشور: اضغط Advanced ثم Go to ثم Allow. بعدها يبدأ تشغيل في صفحة Actions.",
    e3Button: "افتح Apps Script",
    startOver: "ابدأ من جديد",
    noStackSkills: "اختر مجال عملك بالأعلى فتظهر مهاراته هنا.",
    detectedHint: "النقطة تعني أن المهارة موجودة في سيرتك.",
    relocNone: "اختر بلدًا واحدًا على الأقل، أو اختر لا.",
    gulfGroup: "الخليج",
    menaGroup: "الشرق الأوسط وشمال أفريقيا",
    otherGroup: "بقية العالم",
    allGulf: "كل دول الخليج",
    dropMainTouch: "اختر سيرتك الذاتية (PDF)",
    cvRead: (name) => `قُرئ الملف \u2066${name}\u2069.`,
    chooseAnother: "اختر ملفًا آخر",
    phaseManual: "الخطوة 2 بالأسفل.",
    phaseCv: "اختر سيرتك الذاتية بالأسفل.",
    copyFailed: "تعذّر النسخ. النص محدد: اضغط Ctrl+C.",
    foundMore: (n) => ` و${n} غيرها`,
    levels: { junior: "مبتدئ", mid: "متوسط", senior: "خبير" },
    langs: { en: "English", ar: "العربية" },
    yearsHint: (n) => `تُستبعد الوظائف التي تطلب أكثر من ${arYears(n)}.`,
    yearsLow: (level, min) => `وظائف مستوى «${level}» تطلب عادةً ${arYears(min)} أو أكثر، فستُستبعد أغلبها.`,
    yearsFix: (n) => `اجعلها ${arYears(n)}`,
    remoteHint: (c) => `تصلك فقط إذا قال الإعلان إنها متاحة لمن يعيش في ${c}.`,
    repoError: "اكتبه بالشكل owner/name، مثل sara-dev/jobsieve.",
    reading: "جارٍ قراءة سيرتك…",
    foundStack: (s, skills) => `سيرتك تخص \u2068${s}\u2069${skills ? `، مع \u2066${skills}\u2069` : ""}.`,
    foundYears: (n, quote) => `فيها “\u2066${quote}\u2069”، فضُبط المستوى على ذلك.`,
    foundDates: (n) => `مجموع تواريخ خبرتك ${arAbout(n)}، فضُبط المستوى على ذلك.`,
    foundDatesJunior: (n, word) => `مجموع تواريخ خبرتك ${arAbout(n)}، وفيها “\u2066${word}\u2069”، فضُبط المستوى على مبتدئ.`,
    foundHome: (c) => `تذكر ${c}، فاختيرت مكانًا لإقامتك.`,
    foundCheck: "راجع الاختيارات بالأسفل؛ يمكنك تغيير أي منها.",
    foundNothing: "لم نجد في السيرة تقنية أو دورًا من القائمة. اختر مجالك بالأسفل.",
    readFailed: "تعذّرت قراءة هذا الملف كملف PDF فيه نص. اختر اختياراتك بالأسفل.",
    reasons: { senior: "مستوى أعلى", stack: "تقنية أخرى", remote: "غير متاحة لك", nationals: "للمواطنين فقط", role: "دور آخر" },
  },
};

// "about 2 years" from months; under a year is said as such.
function enAbout(months) {
  if (months < 12) return "less than a year";
  const n = Math.round(months / 12);
  return `about ${n} ${n === 1 ? "year" : "years"}`;
}

function arAbout(months) {
  return months < 12 ? "أقل من سنة" : `نحو ${arYears(Math.round(months / 12))}`;
}

// Arabic counts: سنة واحدة، سنتين، 3 سنوات ... 10 سنوات، 11 سنة.
function arYears(n) {
  if (n === 1) return "سنة واحدة";
  if (n === 2) return "سنتين";
  return n >= 3 && n <= 10 ? `${n} سنوات` : `${n} سنة`;
}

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
  start: null, // "cv" or "manual": the rest of the setup shows once one is chosen
  relocateOn: false,
  cvRead: false, // a CV has been read (or failed to read) at least once
  stack: null, // nothing is picked for you
  level: "junior",
  years: 3,
  yearsTouched: false, // until the stepper is used, the level suggests the years
  home: "EG",
  relocate: new Set(),
  remote: true,
  skills: new Set(),
  emailLang: null, // null: follow the page language
  notify: new Set(["email"]), // where the jobs are sent: email, telegram, discord
  botToken: "", // the Telegram bot token for "Find my chat ID": never saved (not in SAVED)
  botTokenShown: false,
  chats: null, // what Telegram answered: { kind, chats }, or { kind: "asking" }
  daily: true,
  linkedin: false, // off unless chosen: against LinkedIn's terms
  googleJobs: true, // shows its step; the JSEARCH_RAPIDAPI_KEY secret is what turns it on
  inboxAlerts: false, // off unless chosen: jobsieve then reads the alert emails in your Gmail
  extraTerms: "",
  exclude: "",
  also: new Set(),
  repo: "",
  token: "", // the GitHub token for "Exact times": never saved (not in SAVED)
  tokenShown: false,
  found: null, // what the CV reading found, kept so it can be shown again in the other language
  detected: { skills: new Set() },
};

const SUGGESTED_YEARS = { junior: 3, mid: 6, senior: 15 };
// Below these, the years gate drops most jobs at the level (a senior job rarely asks for under 5).
const LEVEL_MIN_YEARS = { junior: 0, mid: 3, senior: 5 };
const GULF = "gulf";
const STORE = "jobsieve-setup";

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

// ------------------------------------------------------------------ saving
// The setup sends you to GitHub and Google several times; a phone may drop this tab meanwhile.

const SAVED = ["start", "relocateOn", "cvRead", "stack", "level", "years", "yearsTouched", "home",
  "remote", "emailLang", "daily", "linkedin", "googleJobs", "inboxAlerts", "extraTerms", "exclude", "repo", "found"];
const SAVED_SETS = ["relocate", "skills", "also", "notify"];

function save() {
  const data = Object.fromEntries(SAVED.map((k) => [k, state[k]]));
  for (const k of SAVED_SETS) data[k] = [...state[k]];
  data.detected = [...state.detected.skills];
  try { localStorage.setItem(STORE, JSON.stringify(data)); } catch (_) { /* private mode */ }
}

function restore() {
  let data = null;
  try { data = JSON.parse(localStorage.getItem(STORE) || "null"); } catch (_) { /* ignore */ }
  if (!data) return;
  for (const k of SAVED) if (k in data) state[k] = data[k];
  for (const k of SAVED_SETS) if (Array.isArray(data[k])) state[k] = new Set(data[k]);
  if (Array.isArray(data.detected)) state.detected.skills = new Set(data.detected);
  if (state.stack && !catalog.stacks[state.stack]) state.stack = null;
  if (!catalog.countries[state.home]) state.home = "EG";
  state.notify = new Set(chosen(state.notify));
  if (state.found?.kind === "reading") state.found = null;
  const radio = document.querySelector(`input[name="start"][value="${state.start}"]`);
  if (radio) radio.checked = true;
  $("years").value = state.years;
  for (const [id, key, prop] of [["remote", "remote", "checked"], ["daily", "daily", "checked"], ["linkedin", "linkedin", "checked"],
    ["googleJobs", "googleJobs", "checked"], ["inboxAlerts", "inboxAlerts", "checked"], ["extraTerms", "extraTerms", "value"], ["excludeCompanies", "exclude", "value"],
    ["repo", "repo", "value"]]) {
    $(id)[prop] = state[key];
  }
}

function startOver() {
  try { localStorage.removeItem(STORE); } catch (_) { /* private mode */ }
  window.location.hash = "#setup";
  window.location.reload();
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
  container.replaceChildren(...chipElements(options, selected, onToggle, detected));
}

function chipElements(options, selected, onToggle, detected = new Set()) {
  return options.map(([value, label]) => {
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
  });
}

function stackLabel(stack) {
  return state.ui === "ar" && stack.label_ar ? stack.label_ar : stack.label;
}

// Countries you would move to, the Gulf first: it is where most people here look.
function renderRelocation(codes) {
  const others = codes.filter((c) => c !== state.home);
  const inRegion = (c, r) => catalog.countries[c].regions.includes(r);
  const groups = [
    ["gulfGroup", others.filter((c) => inRegion(c, GULF))],
    ["menaGroup", others.filter((c) => !inRegion(c, GULF) && inRegion(c, "mena"))],
    ["otherGroup", others.filter((c) => !inRegion(c, "mena"))],
  ].filter(([, list]) => list.length);
  const box = $("relocChips");
  box.replaceChildren(...groups.map(([key, list]) => {
    const group = document.createElement("div");
    group.className = "chip-set";
    group.setAttribute("role", "group");
    const head = document.createElement("p");
    head.className = "chip-set-title";
    head.id = `reloc-${key}`;
    head.textContent = t(key);
    group.setAttribute("aria-labelledby", head.id);
    const chips = document.createElement("div");
    chips.className = "chips";
    chips.append(...chipElements(list.map((c) => [c, countryName(c)]), state.relocate,
      (v, on) => toggleIn(state.relocate, v, on)));
    if (key === "gulfGroup" && list.length > 1) {
      const all = document.createElement("button");
      all.type = "button";
      all.className = "chip-all";
      all.textContent = t("allGulf");
      all.addEventListener("click", () => {
        const every = list.every((c) => state.relocate.has(c));
        list.forEach((c) => (every ? state.relocate.delete(c) : state.relocate.add(c)));
        renderForm();
        update();
      });
      chips.append(all);
    }
    group.append(head, chips);
    return group;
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
    radioGroup($(id), "stack", stacks.filter(([, s]) => s.isRole === isRole).map(([k, s]) => [k, stackLabel(s)]),
      state.stack, pick, "tile");
  }

  radioGroup($("levelSeg"), "level", Object.entries(t("levels")), state.level, (v) => {
    state.level = v;
    if (!state.yearsTouched) state.years = SUGGESTED_YEARS[v];
    update();
  });
  radioGroup($("emailLangSeg"), "emailLang", Object.entries(t("langs")), emailLang(), (v) => { state.emailLang = v; update(); });
  renderChannelTiles();

  // Flags are left out: Windows shows them as two letters.
  const codes = Object.keys(catalog.countries);
  const sorted = [...codes].sort((a, b) => countryName(a).localeCompare(countryName(b), state.ui));
  const home = $("home");
  home.replaceChildren(...sorted.map((code) => {
    const opt = document.createElement("option");
    opt.value = code;
    opt.textContent = countryName(code);
    opt.selected = code === state.home;
    return opt;
  }));

  radioGroup($("relocSeg"), "relocateOn", Object.entries(t("yesNo")), state.relocateOn ? "yes" : "no",
    (v) => { state.relocateOn = v === "yes"; update(); });
  renderRelocation(codes);
  const skills = skillNames(state.stack);
  if (skills.length) {
    chipGroup($("skillChips"), skills.map((s) => [s, s]), state.skills,
      (v, on) => toggleIn(state.skills, v, on), state.detected.skills);
  } else {
    $("skillChips").replaceChildren(Object.assign(document.createElement("p"), { className: "empty", textContent: t("noStackSkills") }));
  }
  $("detectedHint").hidden = !skills.some((s) => state.detected.skills.has(s));
  $("detectedHint").textContent = t("detectedHint");
  chipGroup($("alsoChips"), stacks.filter(([k]) => k !== state.stack).map(([k, s]) => [k, stackLabel(s)]), state.also,
    (v, on) => toggleIn(state.also, v, on));
  // An example drawn from the chosen stack, not always .NET's.
  $("extraTerms").placeholder = skills.length >= 2 ? `${skills.slice(-2).join(", ")}…` : "";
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
  const relocate = [...(state.relocateOn ? state.relocate : [])].filter((c) => c !== state.home).sort((a, b) => order.indexOf(a) - order.indexOf(b));
  const skills = skillNames(state.stack).filter((s) => state.skills.has(s));
  const lines = [
    "# jobsieve profile, made with the setup page.",
    "# Every field is explained in profile.example.yml.",
    "",
    state.stack ? `${catalog.stacks[state.stack].isRole ? "role" : "stack"}: ${state.stack}`
      : "stack:  # pick what you do in step 2",
    `level: ${state.level}`,
    `max_years_experience: ${state.years}`,
    `home_country: ${state.home}`,
    `relocate_to: ${codes(relocate)}`,
    `remote: ${state.remote}`,
    `highlight_skills: ${list(skills)}`,
    `email_language: ${emailLang()}`,
    notifyLine(state.notify),
    `daily_report: ${state.daily}`,
    `linkedin: ${state.linkedin}`,
    `inbox_alerts: ${state.inboxAlerts}`,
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

// ------------------------------------------------------------------ how it reaches you

const CHANNEL_ICONS = {
  email: "M3 6h18v12H3z M3 6l9 7 9-7",
  telegram: "M21 4 3 11l6 2.5 2.5 6.5L21 4z M9 13.5 21 4",
  discord: "M4 5h16v11h-9l-5 4v-4H4z M9 10.5h.01 M12 10.5h.01 M15 10.5h.01",
};

function renderChannelTiles() {
  $("notifyTiles").replaceChildren(...CHANNELS.map((channel) => {
    const wrap = document.createElement("label");
    wrap.className = "channel";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.value = channel;
    input.checked = state.notify.has(channel);
    input.addEventListener("change", () => {
      // One channel always stays: a profile that sends nowhere would run for nothing.
      const last = !input.checked && state.notify.size === 1;
      if (last) input.checked = true;
      else if (input.checked) state.notify.add(channel);
      else state.notify.delete(channel);
      $("notifyKeep").textContent = last ? t("notifyKeep") : "";
      update();
    });
    const card = document.createElement("span");
    card.className = "channel-card";
    const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    icon.setAttribute("viewBox", "0 0 24 24");
    icon.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", CHANNEL_ICONS[channel]);
    icon.append(path);
    const name = document.createElement("strong");
    name.textContent = t("channelNames")[channel];
    const text = document.createElement("span");
    text.textContent = t("channelTexts")[channel];
    card.append(icon, name, text);
    wrap.append(input, card);
    return wrap;
  }));
}

// Step 3 shows the steps of the chosen channels and ways to find jobs only.
function renderChannels() {
  const channels = chosen(state.notify);
  for (const channel of CHANNELS) $(`${channel}Setup`).hidden = !channels.includes(channel);
  document.querySelectorAll("[data-channel]").forEach((el) => { el.hidden = !channels.includes(el.dataset.channel); });
  // The job alerts are read with the Gmail secrets, so their step shows whatever the channels.
  $("emailSetup").hidden = !(channels.includes("email") || state.inboxAlerts);
  $("inboxNote").hidden = !state.inboxAlerts;
  $("googleSetup").hidden = !state.googleJobs;
  $("alertsSetup").hidden = !state.inboxAlerts;
  const needs = channels.map((c) => t("needItems")[c]);
  if (state.inboxAlerts && !channels.includes("email")) needs.push(t("needItems").email);
  if (state.googleJobs) needs.push(t("needItems").google);
  $("needs").textContent = t("needs")(needs)
    + (channels.includes("email") ? ` ${t("needsEmailNote")}` : "")
    + (state.inboxAlerts ? ` ${t("needsInboxNote")}` : "");

  const token = state.botToken.trim();
  const badToken = Boolean(token) && !looksLikeBotToken(token);
  $("tgError").hidden = !badToken;
  $("tgError").textContent = t("tgTokenError");
  $("tgToken").setAttribute("aria-invalid", badToken ? "true" : "false");
  $("tgToken").type = state.botTokenShown ? "text" : "password";
  $("tgShow").textContent = state.botTokenShown ? t("tokenHide") : t("tokenShow");
  $("tgShow").setAttribute("aria-pressed", String(state.botTokenShown));
  const asking = state.chats?.kind === "asking";
  $("tgFind").disabled = asking || !looksLikeBotToken(token);
  $("tgFind").textContent = asking ? t("tgFinding") : t("tgFind");

  const kind = state.chats?.kind;
  const found = kind === "ok" ? state.chats.chats : [];
  const messages = { none: t("tgNone"), token: t("tgBadToken"), taken: t("tgTaken"), failed: t("tgFailed") };
  $("tgStatus").textContent = kind === "ok" ? t("tgFound")(found.length) : (messages[kind] || "");
  $("tgChats").hidden = !found.length;
  $("tgChats").replaceChildren(...found.map((chat) => {
    const item = document.createElement("li");
    const id = document.createElement("code");
    id.dir = "ltr";
    id.translate = false;
    id.textContent = chat.id;
    const who = document.createElement("span");
    who.textContent = [chat.name, t("tgChatKinds")[chat.kind]].filter(Boolean).join(", ");
    const copy = document.createElement("button");
    copy.type = "button";
    copy.className = "copy-name";
    copy.setAttribute("aria-label", t("copyChat")(chat.id));
    copy.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 8h11v11H8z M5 16V5h11"/></svg>';
    copy.addEventListener("click", () => copyText(copy, chat.id));
    item.append(id, copy, who);
    return item;
  }));
}

async function copyText(button, text) {
  try {
    await navigator.clipboard.writeText(text);
    button.classList.add("done");
    setTimeout(() => button.classList.remove("done"), 1500);
  } catch (_) { /* the text is on the page and can be selected */ }
}

// The bot's recent messages, read from Telegram by this page. The token goes nowhere else.
async function findChats() {
  const token = state.botToken.trim();
  if (!looksLikeBotToken(token)) return;
  state.chats = { kind: "asking" };
  renderChannels();
  let answer;
  try {
    const response = await fetch(updatesUrl(token), { cache: "no-store", referrerPolicy: "no-referrer" });
    answer = readUpdates(response.status, await response.json().catch(() => null));
  } catch (_) {
    answer = { kind: "failed", chats: [] };
  }
  // The token may have been changed while Telegram was answering.
  if (state.botToken.trim() === token) state.chats = answer;
  renderChannels();
}

// ------------------------------------------------------------------ exact times

let scriptTemplate = null;

async function loadScriptTemplate() {
  if (scriptTemplate !== null) return;
  try {
    scriptTemplate = await (await fetch("apps_script.gs")).text();
  } catch (err) {
    console.warn("apps_script.gs not loaded:", err);
    scriptTemplate = "";
  }
  update();
}

// The script with the user's values, or null with the reason in scriptWait.
function exactScript() {
  const repo = parseRepo(state.repo);
  const token = state.token.trim();
  if (!repo || !token || !looksLikeToken(token) || !scriptTemplate) return null;
  const [owner, name] = repo.split("/");
  return fillScript(scriptTemplate, { owner, repo: name, token, timeZone: catalog.countries[state.home].timezone });
}

function renderExact() {
  const repo = parseRepo(state.repo);
  const token = state.token.trim();
  const link = $("tokenLink");
  link.href = tokenLink(repo ? repo.split("/")[0] : "");

  const badToken = Boolean(token) && !looksLikeToken(token);
  $("tokenError").hidden = !badToken;
  $("tokenError").textContent = t("tokenError");
  $("token").setAttribute("aria-invalid", badToken ? "true" : "false");
  $("token").type = state.tokenShown ? "text" : "password";
  $("tokenShow").textContent = state.tokenShown ? t("tokenHide") : t("tokenShow");
  $("tokenShow").setAttribute("aria-pressed", String(state.tokenShown));

  const script = exactScript();
  const zone = catalog.countries[state.home].timezone;
  $("scriptWait").textContent = !repo ? t("scriptWaitRepo") : script ? t("scriptReady")(zone) : t("scriptWaitToken");
  $("scriptPreview").hidden = !script;
  $("scriptPreview").textContent = script ? scriptSummary(script, token) : "";
  $("scriptSource").hidden = !script;
  $("scriptSource").href = `https://github.com/${templateRepo()}/blob/main/site/apps_script.gs`;
  $("scriptCopy").disabled = !script;
}

function updateLinks(yaml) {
  const tpl = templateRepo();
  $("templateLink").href = `https://github.com/${tpl}/generate`;
  $("repoLink").href = `https://github.com/${tpl}`;
  $("readmeLink").href = `https://github.com/${tpl}#readme`;
  $("updatesLink").href = `https://github.com/${tpl}${state.ui === "ar" ? "/blob/main/README.ar.md#التحديثات" : "#updates"}`;

  const repo = parseRepo(state.repo);
  const error = $("repoError");
  // Only once the name could be complete: not on the first letter.
  const showError = Boolean(state.repo.trim()) && !repo && (state.repo.includes("/") || state.repoBlurred);
  error.hidden = !showError;
  error.textContent = t("repoError");
  $("repo").setAttribute("aria-invalid", showError ? "true" : "false");
  const wait = $("linksWait");
  wait.hidden = Boolean(repo && state.stack);
  wait.textContent = repo ? t("linksWaitStack") : t("linksWait");
  const targets = {
    newFileLink: `https://github.com/${repo}/new/main?filename=profile.yml&value=${encodeURIComponent(yaml)}`,
    actionsLink: `https://github.com/${repo}/actions/workflows/jobsieve.yml`,
  };
  const links = Object.entries(targets).map(([id, href]) => [$(id), href]);
  // One "Add a secret" button under each channel's steps, and one for Google Jobs.
  for (const link of document.querySelectorAll(".secrets-link")) {
    links.push([link, `https://github.com/${repo}/settings/secrets/actions/new`]);
  }
  for (const [link, href] of links) {
    const id = link.id;
    // Off links stay in the tab order, with the reason read out (aria-describedby="linksWait").
    if (repo && (id !== "newFileLink" || state.stack)) {
      link.href = href;
      link.removeAttribute("aria-disabled");
    } else {
      link.href = "#";
      link.setAttribute("aria-disabled", "true");
    }
  }
}

// ------------------------------------------------------------------ everything that follows a change

// The form, the preview and the repository step wait until a way in is chosen; with a CV,
// until it has been read.
// The form shows for "by hand" at once, and for "my CV" only once a CV was read. Choices made
// by hand are kept when switching paths; reading a CV then fills them in.
function formReady() {
  return state.start === "manual" || (state.start === "cv" && state.cvRead);
}

function updatePhase() {
  const ready = formReady();
  $("cvPanel").hidden = state.start !== "cv";
  $("startOver").hidden = !state.start;
  for (const id of ["stepForm", "stepPreview", "stepRepo"]) $(id).hidden = !ready;
  $("setup").classList.toggle("choosing", !ready);
  $("relocMore").hidden = !state.relocateOn;
  const noneYet = state.relocateOn && ![...state.relocate].some((c) => c !== state.home);
  $("relocNone").hidden = !noneYet;
  $("relocNone").textContent = t("relocNone");

  // "from your CV" next to what the CV set, while it still holds the CV's value.
  const f = state.start === "cv" && state.found?.kind === "ok" ? state.found : null;
  const shown = {
    stack: Boolean(f?.stack) && state.stack === f.stack,
    level: f?.years != null && state.years === f.suggestedYears,
    skills: Boolean(f?.skills?.length) && state.stack === f.stack,
    home: Boolean(f?.home) && state.home === f.home,
  };
  document.querySelectorAll("[data-from]").forEach((el) => {
    el.hidden = !shown[el.dataset.from];
    el.textContent = t("fromCv");
  });
}

function update() {
  updatePhase();
  save();
  $("years").value = state.years;
  $("yearsHint").textContent = t("yearsHint")(state.years);
  const min = LEVEL_MIN_YEARS[state.level];
  $("yearsLow").hidden = state.years >= min;
  $("yearsLowText").textContent = t("yearsLow")(t("levels")[state.level], min);
  $("yearsFix").textContent = t("yearsFix")(SUGGESTED_YEARS[state.level]);
  $("remoteHint").textContent = t("remoteHint")(countryName(state.home));
  const yaml = profileYaml();
  $("yaml").innerHTML = highlightYaml(yaml);
  updateLinks(yaml);
  renderChannels();
  renderExact();
}

function applyLanguage() {
  const ar = state.ui === "ar";
  document.documentElement.lang = state.ui;
  document.documentElement.dir = ar ? "rtl" : "ltr";
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const value = t(el.dataset.i18n);
    if (typeof value === "string") el.textContent = value;
  });
  document.querySelectorAll("[data-i18n-label]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nLabel)));
  document.querySelectorAll("[data-copy]").forEach((el) => el.setAttribute("aria-label", t("copyName")(el.dataset.copy)));
  const toggle = $("langToggle");
  toggle.textContent = ar ? "English" : "العربية";
  toggle.lang = ar ? "en" : "ar";
  renderForm();
  renderFound();
  renderDrop();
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
    // Keep the line breaks: the Experience heading is found as a line of its own.
    pages.push(content.items.map((item) => item.str + (item.hasEOL ? "\n" : " ")).join(""));
  }
  return pages.join("\n");
}

function wordIndex(text, word) {
  if (!/^[\x00-\x7f]+$/.test(word)) return text.indexOf(word);
  const escaped = word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = new RegExp(`(?:^|[^a-z0-9])${escaped}(?![a-z0-9])`).exec(text);
  return match ? match.index : -1;
}

function hasWord(text, word) {
  return wordIndex(text, word) >= 0;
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
  // Years: the first "N years of (some) experience", as a CV's summary comes first. Taking the
  // largest number anywhere made a fresh graduate senior ("10 years of experience records").
  const patterns = [
    /(\d{1,2})\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:[a-z.#+/-]+\s+){0,3}?experience(?!\s+(?:records?|data|management))/,
    /experience\s*(?:of|:)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b/,
  ];
  const hits = patterns.map((p) => p.exec(text)).filter(Boolean).sort((a, b) => a.index - b.index);
  if (hits.length && Number(hits[0][1]) <= 30) {
    result.years = Number(hits[0][1]);
    result.yearsQuote = raw.slice(hits[0].index, hits[0].index + hits[0][0].length).replace(/\s+/g, " ").trim();
  } else {
    // No "N years of experience": add up the dates under the Experience heading.
    Object.assign(result, fromDates(raw) || {});
  }
  // Home: the first country in the contact lines at the top; clients and employers abroad come
  // later in a CV. With none there, the country named most often.
  const terms = (country) => country.terms.filter((term) => term.length > 3);
  const head = text.slice(0, 300);
  let home = null;
  for (const [code, country] of Object.entries(catalog.countries)) {
    const at = Math.min(...terms(country).map((term) => wordIndex(head, term)).filter((i) => i >= 0));
    if (Number.isFinite(at) && (!home || at < home.at)) home = { code, at };
  }
  if (!home) {
    for (const [code, country] of Object.entries(catalog.countries)) {
      const n = terms(country).filter((term) => hasWord(text, term)).length;
      if (n && (!home || n > home.n)) home = { code, n };
    }
  }
  result.home = home?.code || null;
  return result;
}

function applyDetection(found) {
  if (found.stack) {
    state.stack = found.stack;
    state.detected.skills = new Set(found.skills);
    state.skills = new Set(found.skills);
    state.also.delete(found.stack);
  }
  if (found.juniorWord) {
    state.level = "junior";
    state.years = SUGGESTED_YEARS.junior;
    state.yearsTouched = false;
    found.suggestedYears = state.years;
  } else if (found.years !== null) {
    state.level = found.years < 2 ? "junior" : found.years < 5 ? "mid" : "senior";
    state.years = Math.min(30, Math.max(2, found.years + 2));
    state.yearsTouched = false;
    found.suggestedYears = state.years;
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
  box.classList.toggle("error", f.kind === "failed" || (f.kind === "ok" && !f.stack));
  box.classList.toggle("reading", f.kind === "reading");
  if (f.kind === "reading") { box.replaceChildren(para(t("reading"))); return; }
  if (f.kind === "failed") { box.replaceChildren(para(t("readFailed"))); return; }
  if (!f.stack) { box.replaceChildren(para(t("foundNothing"))); return; }
  const more = f.skills.length > 4 ? t("foundMore")(f.skills.length - 4) : "";
  const lines = [t("foundStack")(stackLabel(catalog.stacks[f.stack]), f.skills.slice(0, 4).join(", ") + more)];
  if (f.juniorWord) lines.push(t("foundDatesJunior")(f.months, f.juniorWord));
  else if (f.months != null) lines.push(t("foundDates")(f.months));
  else if (f.years !== null) lines.push(t("foundYears")(f.years, f.yearsQuote || ""));
  if (f.home) lines.push(t("foundHome")(countryName(f.home)));
  lines.push(t("foundCheck"));
  box.replaceChildren(...lines.map(para));
}

function para(text) {
  const p = document.createElement("p");
  p.textContent = text;
  return p;
}

function renderDrop() {
  const touch = window.matchMedia("(pointer: coarse)").matches;
  const name = state.found?.fileName;
  const done = state.cvRead && name;
  $("drop").classList.toggle("done", Boolean(done));
  $("dropMain").textContent = done ? t("cvRead")(name) : t(touch ? "dropMainTouch" : "dropMain");
  $("dropNote").textContent = done ? t("chooseAnother") : t("dropNote");
}

async function readCv(file) {
  if (!file) return;
  state.found = { kind: "reading", fileName: file.name };
  renderFound();
  try {
    const text = await pdfText(file);
    if (text.replace(/\s/g, "").length < 40) throw new Error("no text");
    const found = detect(text);
    applyDetection(found);
    state.found = { kind: "ok", fileName: file.name, ...found };
  } catch (err) {
    console.warn("CV not read:", err);
    state.found = { kind: "failed", fileName: file.name };
  }
  state.cvRead = true;
  renderForm();
  renderFound();
  renderDrop();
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
    if (!Number.isNaN(n)) { state.years = Math.min(30, Math.max(0, n)); state.yearsTouched = true; update(); }
  });
  document.querySelectorAll(".stepper button").forEach((b) => b.addEventListener("click", () => {
    state.years = Math.min(30, Math.max(0, state.years + Number(b.dataset.step)));
    state.yearsTouched = true;
    update();
  }));
  $("yearsFix").addEventListener("click", () => {
    state.years = SUGGESTED_YEARS[state.level];
    state.yearsTouched = false;
    update();
    $("years").focus();
  });
  $("remote").addEventListener("change", (e) => { state.remote = e.target.checked; update(); });
  $("daily").addEventListener("change", (e) => { state.daily = e.target.checked; update(); });
  $("linkedin").addEventListener("change", (e) => { state.linkedin = e.target.checked; update(); });
  $("googleJobs").addEventListener("change", (e) => { state.googleJobs = e.target.checked; update(); });
  $("inboxAlerts").addEventListener("change", (e) => { state.inboxAlerts = e.target.checked; update(); });
  $("extraTerms").addEventListener("input", (e) => { state.extraTerms = e.target.value; update(); });
  $("excludeCompanies").addEventListener("input", (e) => { state.exclude = e.target.value; update(); });
  $("repo").addEventListener("input", (e) => { state.repo = e.target.value; update(); });
  $("repo").addEventListener("blur", () => { state.repoBlurred = true; update(); });
  $("exact").addEventListener("toggle", () => { if ($("exact").open) loadScriptTemplate(); });
  $("token").addEventListener("input", (e) => { state.token = e.target.value; renderExact(); });
  $("tokenShow").addEventListener("click", () => { state.tokenShown = !state.tokenShown; renderExact(); });
  $("scriptCopy").addEventListener("click", async () => {
    const script = exactScript();
    if (!script) return;
    try {
      await navigator.clipboard.writeText(script);
      $("scriptCopied").textContent = t("copiedMsg");
    } catch (_) {
      $("scriptCopied").textContent = t("scriptCopyFailed");
    }
    setTimeout(() => { $("scriptCopied").textContent = ""; }, 2500);
  });
  document.querySelectorAll(".needs-repo").forEach((link) => link.addEventListener("click", (e) => {
    if (link.getAttribute("aria-disabled") === "true") e.preventDefault();
  }));
  document.querySelectorAll("[data-copy]").forEach((button) => button.addEventListener("click", () => copyText(button, button.dataset.copy)));
  $("tgToken").addEventListener("input", (e) => { state.botToken = e.target.value; state.chats = null; renderChannels(); });
  $("tgShow").addEventListener("click", () => { state.botTokenShown = !state.botTokenShown; renderChannels(); });
  $("tgFind").addEventListener("click", findChats);
  $("startOver").addEventListener("click", startOver);

  document.querySelectorAll('input[name="start"]').forEach((radio) => radio.addEventListener("change", () => {
    state.start = radio.value;
    // The email language is fixed when the setup starts, so turning the page to the other
    // language later does not change it behind your back.
    if (!state.emailLang) state.emailLang = state.ui;
    $("phaseStatus").textContent = radio.value === "cv" ? t("phaseCv") : t("phaseManual");
    renderForm();
    update();
  }));
  $("cvFile").addEventListener("change", (e) => {
    readCv(e.target.files[0]);
    e.target.value = ""; // so choosing the same file again reads it again
  });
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
    } catch (_) {
      const range = document.createRange();
      range.selectNodeContents($("yaml"));
      window.getSelection().removeAllRanges();
      window.getSelection().addRange(range);
      $("copied").textContent = t("copyFailed");
    }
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
  restore();
  bindInputs();
  applyLanguage();
  runSieve();
}

start().catch((err) => {
  console.error(err);
  // Shown in both languages: the language strings may not have been applied yet.
  $("loadError").hidden = false;
  document.querySelectorAll('input[name="start"]').forEach((radio) => { radio.disabled = true; });
});
