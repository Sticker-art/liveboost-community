# LiveBoost Community (MVP)

Telegram community-promotion bot. Members submit public YouTube livestream links; an admin reviews them and shares approved links in the group. It does **not** create viewers, watch hours, accounts, or automated comments.

## Commands
- `/start`, `/help` — instructions
- `/rules` — community rules
- `/submit https://www.youtube.com/live/VIDEO_ID` — submit a stream
- Admin: `/queue`, `/approve ID`, `/reject ID`, `/promote ID`

## 1) Telegram setup
1. Open Telegram and message **@BotFather**.
2. Run `/newbot`, choose a display name and username.
3. Copy the bot token. Keep it private.
4. Add the bot to your public Telegram group as an administrator with permission to post messages.
5. Find your numeric Telegram user ID using a trusted ID bot or a small `getUpdates` test after messaging your bot. Put your numeric ID in `ADMIN_IDS`.
6. Optional: set `GROUP_ID` to your group's numeric ID (often starts with `-100`). If blank, approved links are posted in the admin chat instead.

## 2) Deploy free on Render
1. Create a GitHub repository named `liveboost-community`.
2. Upload all files from this project to the repository.
3. Sign in at https://render.com and choose **New → Web Service**.
4. Connect the GitHub repository. Choose the Free instance.
5. Build command: `pip install -r requirements.txt`
6. Start command: `gunicorn bot:app`
7. Add environment variables:
   - `BOT_TOKEN` = token from BotFather
   - `WEBHOOK_SECRET` = a long random string (letters/numbers only; at least 32 characters)
   - `PUBLIC_URL` = your Render service URL, e.g. `https://liveboost-community.onrender.com` (no trailing slash)
   - `ADMIN_IDS` = your numeric Telegram user ID
   - `GROUP_ID` = numeric public group ID, or leave blank
8. Deploy and wait until the service is live.
9. Open this URL once in a browser, replacing values:
   `https://YOUR-SERVICE.onrender.com/setup-webhook?key=YOUR_WEBHOOK_SECRET`
   It should return `{"webhook":true}` or a successful result object.
10. Open your Telegram bot and send `/start`, then try `/submit https://www.youtube.com/live/VIDEO_ID`.

## 3) Important free-tier limitations
- Render Free web services spin down after 15 minutes without inbound traffic and can take about a minute to wake. The first Telegram update after sleep may be delayed.
- Render free services can restart and have ephemeral local files. This MVP uses SQLite locally, so the submission queue can be lost on restart/redeploy/spin-down. For a durable public community, connect a persistent database before relying on it.
- Free hosting is not guaranteed 24/7. Do not use uptime-pinging tricks to evade provider limits.

## Safety / community rules
- Promote links to real people; members decide whether to watch.
- No viewbots, forced watch-time exchange, fake accounts, or automated/copy-pasted comments.
- Encourage honest, relevant comments only. Respect YouTube's fake-engagement rules.

## Local run (optional)
Python 3.11+:
```bash
pip install -r requirements.txt
export BOT_TOKEN='...'
export WEBHOOK_SECRET='long-random-secret'
export PUBLIC_URL='https://your-public-https-domain'
export ADMIN_IDS='123456789'
export GROUP_ID='-1001234567890'
python bot.py
```
For local development you need a public HTTPS URL to receive Telegram webhooks.
