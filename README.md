# 🔮 The Amethyst Watchtower v1.0
Always watching. Always protecting. | Mama Bear’s Server

## Installation (Railway)
1. Create a new application in the Discord Developer Portal, then its bot. Enable **Server Members Intent** and **Message Content Intent** on its Bot page. Copy its token into Railway only; never commit or share it.
2. Invite the bot with the bot and applications.commands scopes. Give it View Channels, Send Messages, Embed Links, Read Message History; add Manage Messages for optional deletion, Moderate Members for optional timeouts, and Manage Roles for optional channel permission changes. Put its role above the roles it would moderate. Administrator is not recommended.
3. In your Discord server, enable Developer Mode and copy the server ID, the private security log channel ID and each authorized staff role ID. Create a private #watchtower-alerts channel: deny View Channel to @everyone, allow only your designated staff and this bot. Administrators inherently have access.
4. Extract this ZIP and upload the files (including Dockerfile and requirements.txt) into a new private GitHub repository, at its root. Create a Railway service from that repository; the included Dockerfile starts the bot. No domain or public port is needed. Use one replica.
5. Add a Railway volume mounted at /data. Enter the required variables below in Railway Variables and deploy. Don't put the token in source control.
6. Watch Railway logs for “Watchtower online”; in Discord run /watchtower status as staff. If commands don't appear, confirm GUILD_ID and the bot's application command authorization.

## Required variables
DISCORD_TOKEN, GUILD_ID, ALERT_CHANNEL_ID, STAFF_ROLE_IDS (comma-separated role IDs). DATA_DIR defaults to /data; change only if your volume is mounted elsewhere.

## Optional variables and defaults
See .env.example (copy values to Railway Variables, not a public repository).
- SPAM_MESSAGES=7 and SPAM_WINDOW_SECONDS=10: per-member message flood anywhere in the server.
- NEW_ACCOUNT_DAYS=7; younger accounts trigger staff review, never punishment by age.
- RAID_JOINS=8; RAID_WINDOW_SECONDS=30: burst joins alert for staff review.
- BLOCKED_DOMAINS: comma-separated exact domains (and subdomains) you have verified should be blocked. No external threat feed is used.
- TRUSTED_DOMAINS: comma-separated exact domains (and subdomains) to exempt from URL heuristics. FLAG_INVITES=false is a separate invite flag.
- TRUSTED_ROLE_IDS: trusted members exempt from automatic detection; staff/admins also exempt.
- AUTO_TIMEOUT=false; TIMEOUT_SECONDS=300: opt-in temporary timeout for flood or configured blocked domains only.
- DELETE_BLOCKED_LINKS=false: opt-in deletion for configured blocked domains, including edited messages seen in cache.
- LOCKDOWN_CHANNEL_ID: optional designated channel for manual or automatic default-role send restriction.
- AUTO_LOCKDOWN=false: opt-in restriction during detected join bursts. Does not affect every channel; explicit role/member allows can override it. Review permissions and test first.
- LOG_RETENTION_DAYS=30: database history retention; Discord posts remain until staff remove them.

## Commands
- /watchtower status — private configuration check
- /watchtower history — last eight logged events, staff only
- /watchtower lock — administrator only; deny @everyone send_messages for the configured channel
- /watchtower unlock — administrator only; restore saved previous send_messages permission

## Safe rollout and limitations
Start in alert-only mode. Test using a dedicated member test account and channel, or add a harmless domain to BLOCKED_DOMAINS and post a test link. Heuristic checks for misleading URL user-info, lookalike Discord/Nitro domains and internationalized domains may produce false positives. The bot does not visit links, inspect attachments, validate threat intelligence, ban users, or detect all phishing/raids. Alert messages omit the URL and message text. In-memory counters reset on restart; saved history and lockdown state persist on the volume. Repeated alerts are throttled. If the private alert channel fails the access check, events are logged locally rather than publicly posted. Staff should regularly review overrides and logs; use Discord's native safety settings too.
