# GAMERSTEAL CONTROL CENTER

Private Discord owner dashboard. The web app runs on Render; the Discord bot can stay on Caspian/Pterodactyl.

## Included
- Discord OAuth2 login
- Strict single-user allowlist (`DISCORD_OWNER_ID`)
- Server overview (member count, channels, roles)
- Create text/voice channels
- Owner-only ban, kick, timeout and remove-timeout actions
- Responsive dark gaming dashboard

## 1. Discord Developer Portal
Open your existing bot application:
1. OAuth2 > General: copy Client ID and Client Secret.
2. OAuth2 > Redirects: add the exact URL:
   `https://YOUR-RENDER-SERVICE.onrender.com/oauth/callback`
3. Bot page: copy the bot token. Never share it in chat.
4. Invite the bot to your server with permissions needed for the actions you want:
   View Channels, Manage Channels, Ban Members, Kick Members, Moderate Members, View Server Insights (for approximate member counts, where available).
5. The bot's highest role must be above members/roles it moderates.

## 2. Get IDs with Discord Developer Mode
Enable User Settings > Advanced > Developer Mode.
- Right-click your Discord profile > Copy User ID => `DISCORD_OWNER_ID`
- Right-click your server > Copy Server ID => `DISCORD_GUILD_ID`

## 3. Deploy to Render
1. Upload this folder to a GitHub repository.
2. In Render, create a **New Web Service** and connect the repository.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app`
5. Add all variables from `.env.example` in Render Environment.
6. Replace the redirect URI with your real Render URL and add the same URL in Developer Portal OAuth2 Redirects.
7. Deploy.

## Security notes
- Only the Discord account whose ID matches `DISCORD_OWNER_ID` is allowed past OAuth login.
- Keep `DISCORD_BOT_TOKEN`, `DISCORD_CLIENT_SECRET`, and `FLASK_SECRET_KEY` private.
- Never commit `.env` to GitHub.
- Use HTTPS (Render provides it).
- This dashboard talks directly to Discord's REST API using the bot token. It does not need to run a second Discord gateway bot.
- The current web service does not read or modify the bot's private local JSON/database on Caspian. Ticket/application workflows need a shared API or shared database to synchronize with the existing bot.
- Render free services can sleep when idle; first load may take time.
