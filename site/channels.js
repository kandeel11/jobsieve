// "How it reaches you" on the setup page: the channels a profile may name, the secrets each
// one needs, and the Telegram chat ID helper. No DOM here, so tests run it with node
// (tests/test_site_channels.py). A bot token typed into the page goes to api.telegram.org and
// nowhere else, and is never saved.

// As in jobsieve/profile.py (CHANNELS) and jobsieve/notify.py (REQUIRED). A test compares them.
export const CHANNELS = ["email", "telegram", "discord"];
export const SECRETS = {
  email: ["GMAIL_USER", "GMAIL_APP_PASSWORD"],
  telegram: ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"],
  discord: ["DISCORD_WEBHOOK_URL"],
};

// The chosen channels in the fixed order, whatever order they were ticked in. Email when none.
export function chosen(set) {
  const picked = CHANNELS.filter((channel) => set.has(channel));
  return picked.length ? picked : ["email"];
}

// The profile.yml line.
export function notifyLine(set) {
  return `notify: [${chosen(set).join(", ")}]`;
}

// A bot token as @BotFather gives it: the bot's number, a colon, then about 35 characters.
const BOT_TOKEN = /^\d{6,}:[A-Za-z0-9_-]{30,}$/;

export function looksLikeBotToken(token) {
  return BOT_TOKEN.test(token.trim());
}

// A plain GET: Telegram answers it from any page, while a JSON POST from a page is refused.
export function updatesUrl(token) {
  return `https://api.telegram.org/bot${token.trim()}/getUpdates`;
}

function chatName(chat) {
  return chat.title || [chat.first_name, chat.last_name].filter(Boolean).join(" ") || chat.username || "";
}

// The chats the bot has heard from, private ones first, each once: [{ id, name, kind }].
export function chatsFrom(updates) {
  const found = new Map();
  for (const update of Array.isArray(updates) ? updates : []) {
    for (const key of ["message", "edited_message", "channel_post", "my_chat_member"]) {
      const chat = update?.[key]?.chat;
      if (chat && Number.isSafeInteger(chat.id) && !found.has(chat.id)) {
        found.set(chat.id, { id: String(chat.id), name: chatName(chat), kind: chat.type || "private" });
      }
    }
  }
  return [...found.values()].sort((a, b) => (b.kind === "private") - (a.kind === "private"));
}

// What Telegram's answer means for the person at the page:
//   ok      - chats were found            none  - the bot has heard from nobody yet
//   token   - Telegram refuses the token  taken - another program reads this bot's messages
//   failed  - anything else
export function readUpdates(status, body) {
  if (status === 401 || status === 404) return { kind: "token", chats: [] };
  if (status === 409) return { kind: "taken", chats: [] };
  if (status !== 200 || !body || body.ok !== true) return { kind: "failed", chats: [] };
  const chats = chatsFrom(body.result);
  return { kind: chats.length ? "ok" : "none", chats };
}
