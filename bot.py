import asyncio, os, logging, time, json, sqlite3
from collections import defaultdict, deque
from datetime import timedelta
import discord
from discord import app_commands
from discord.ext import commands, tasks
from detect import link_flags, record

logging.basicConfig(level=logging.INFO)
log = logging.getLogger('watchtower')
def envint(k, default=0): return int(os.getenv(k) or default)
def ids(k): return {int(x.strip()) for x in os.getenv(k,'').split(',') if x.strip()}
def strs(k): return {x.strip().lower().rstrip('.') for x in os.getenv(k,'').split(',') if x.strip()}
def yes(k): return os.getenv(k,'false').lower() in ('1','true','yes')
GUILD = envint('GUILD_ID'); ALERT = envint('ALERT_CHANNEL_ID')
STAFF = ids('STAFF_ROLE_IDS'); EXEMPT = ids('TRUSTED_ROLE_IDS')
TRUSTED = strs('TRUSTED_DOMAINS'); BLOCKED = strs('BLOCKED_DOMAINS')
LOCK_CHANNEL = envint('LOCKDOWN_CHANNEL_ID')
DATA = os.getenv('DATA_DIR','/data'); os.makedirs(DATA,exist_ok=True)
db = sqlite3.connect(os.path.join(DATA,'watchtower.sqlite3'))
db.execute('CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts INTEGER, kind TEXT, member TEXT, channel TEXT, detail TEXT)')
db.execute('CREATE TABLE IF NOT EXISTS locks (channel TEXT PRIMARY KEY, previous INTEGER)')
db.commit()
intents = discord.Intents.default(); intents.members=True; intents.message_content=True
class WatchBot(commands.Bot):
    async def setup_hook(self):
        await self.tree.sync(guild=discord.Object(id=GUILD))
        cleanup.start()
bot=WatchBot(command_prefix='!watchtower-unused ', intents=intents, allowed_mentions=discord.AllowedMentions.none())
guild_obj=discord.Object(id=GUILD)
messages=defaultdict(deque); joins=deque(); last_alert={}; lock=asyncio.Lock()

def staff(member):
    return isinstance(member,discord.Member) and (member.guild_permissions.administrator or bool({r.id for r in member.roles}&STAFF))
def exempt(member):
    return staff(member) or bool({r.id for r in member.roles}&EXEMPT)
def secure(channel):
    # Effective permissions: only configured staff and administrators (plus this bot).
    if not isinstance(channel,discord.TextChannel) or channel.permissions_for(channel.guild.default_role).view_channel: return False
    for r in channel.guild.roles:
        if r.id not in STAFF and not r.permissions.administrator and not (r.is_bot_managed() and r in channel.guild.me.roles) and channel.permissions_for(r).view_channel:
            return False
    for target, overwrite in channel.overwrites.items():
        if isinstance(target,discord.Member) and target.id != bot.user.id and not staff(target) and overwrite.view_channel is True: return False
    return True

async def alert(guild, kind, member_id, channel_id, detail):
    now=int(time.time()); key=(kind,member_id)
    if now-last_alert.get(key,0)<30: return
    last_alert[key]=now
    db.execute('INSERT INTO events(ts,kind,member,channel,detail) VALUES (?,?,?,?,?)',(now,kind,str(member_id),str(channel_id),detail)); db.commit()
    ch=guild.get_channel(ALERT)
    if not secure(ch):
        log.warning('Alert withheld: configure a private staff-only alert channel. Event recorded: %s',kind); return
    e=discord.Embed(title='🔮 Watchtower • '+kind, description=detail, color=0x9b72cf)
    if member_id: e.add_field(name='Member ID',value=str(member_id))
    if channel_id: e.add_field(name='Channel ID',value=str(channel_id))
    try: await ch.send(embed=e)
    except discord.HTTPException: log.exception('Unable to send private alert')

async def timeout(member,reason):
    if not yes('AUTO_TIMEOUT') or exempt(member) or member.guild.owner_id==member.id or member.top_role>=member.guild.me.top_role: return 'No automatic timeout.'
    try:
        await member.timeout(timedelta(seconds=max(10,min(envint('TIMEOUT_SECONDS',300),86400))),reason=reason)
        return 'Temporary timeout applied.'
    except discord.HTTPException: return 'Timeout failed (check role hierarchy/permissions).'

async def lockdown(guild, enable):
    ch=guild.get_channel(LOCK_CHANNEL)
    if not isinstance(ch,discord.TextChannel): return 'No valid LOCKDOWN_CHANNEL_ID configured.'
    async with lock:
        row=db.execute('SELECT previous FROM locks WHERE channel=?',(str(ch.id),)).fetchone()
        ow=ch.overwrites_for(guild.default_role)
        if enable:
            if row: return 'Lockdown is already recorded.'
            old=ow.send_messages
            db.execute('INSERT INTO locks VALUES (?,?)',(str(ch.id),None if old is None else int(old))); db.commit()
            try:
                ow.send_messages=False
                await ch.set_permissions(guild.default_role,overwrite=ow,reason='Amethyst Watchtower lockdown')
            except discord.HTTPException:
                db.execute('DELETE FROM locks WHERE channel=?',(str(ch.id),)); db.commit()
                return 'Lockdown failed; check permissions.'
            return 'Default-role sending disabled in the configured channel. Explicit role/member allows may override this.'
        if not row: return 'No saved lockdown to restore.'
        try:
            ow.send_messages=None if row[0] is None else bool(row[0])
            await ch.set_permissions(guild.default_role,overwrite=None if ow.is_empty() else ow,reason='Amethyst Watchtower unlock')
        except discord.HTTPException: return 'Restore failed; saved state retained.'
        db.execute('DELETE FROM locks WHERE channel=?',(str(ch.id),)); db.commit()
        return 'Original default-role send permission restored.'

@bot.event
async def on_ready(): log.info('Watchtower online as %s',bot.user)
@bot.event
async def on_member_join(member):
    if member.guild.id!=GUILD or member.bot or exempt(member): return
    age=(discord.utils.utcnow()-member.created_at).total_seconds()/86400
    if age<envint('NEW_ACCOUNT_DAYS',7):
        await alert(member.guild,'New account',member.id,0,f'Account age: {age:.1f} days. Review only; not proof of wrongdoing.')
    count=record(joins,time.monotonic(),envint('RAID_WINDOW_SECONDS',30))
    if count>=envint('RAID_JOINS',8):
        action=''
        if yes('AUTO_LOCKDOWN'): action=await lockdown(member.guild,True)
        await alert(member.guild,'Possible raid',0,0,f'{count} joins in the configured window. {action}')

@bot.event
async def on_message(message):
    if not message.guild or message.guild.id!=GUILD or not isinstance(message.author,discord.Member) or message.author.bot or exempt(message.author): return
    member=message.author
    n=record(messages[member.id],time.monotonic(),envint('SPAM_WINDOW_SECONDS',10))
    if n>=envint('SPAM_MESSAGES',7) and time.time()-last_alert.get(('Spam/flood',member.id),0)>=30:
        result=await timeout(member,'Watchtower message flooding')
        await alert(message.guild,'Spam/flood',member.id,message.channel.id,f'{n} messages in window. {result}')
    await inspect_links(message)

async def inspect_links(message):
    member=message.author
    flags=link_flags(message.content,BLOCKED,TRUSTED,yes('FLAG_INVITES'))
    if flags:
        hard='Configured blocked domain' in flags
        result='Review only; heuristic flags are not proof.'
        if hard and yes('DELETE_BLOCKED_LINKS'):
            try: await message.delete(); result='Message removed.'
            except discord.HTTPException: result='Removal failed; check permissions.'
        if hard and time.time()-last_alert.get(('Link alert',member.id),0)>=30:
            result+=' '+await timeout(member,'Watchtower blocked domain')
        await alert(message.guild,'Link alert',member.id,message.channel.id,', '.join(sorted(flags))+'. '+result+' Raw URL omitted for safety.')

@bot.event
async def on_message_edit(before,after):
    if not after.guild or after.guild.id!=GUILD or not isinstance(after.author,discord.Member) or after.author.bot or exempt(after.author) or before.content==after.content: return
    await inspect_links(after)

@tasks.loop(minutes=10)
async def cleanup():
    now=time.monotonic(); window=envint('SPAM_WINDOW_SECONDS',10)
    for k,q in list(messages.items()):
        if not q or q[-1]<now-window: messages.pop(k,None)
    for k,v in list(last_alert.items()):
        if v<time.time()-3600: last_alert.pop(k,None)
    db.execute('DELETE FROM events WHERE ts < ?', (int(time.time())-max(1,envint('LOG_RETENTION_DAYS',30))*86400,)); db.commit()

group=app_commands.Group(name='watchtower',description='Private Watchtower controls')
@group.command(description='Check security configuration')
async def status(i:discord.Interaction):
    if not staff(i.user): return await i.response.send_message('Staff only.',ephemeral=True)
    ch=i.guild.get_channel(ALERT)
    await i.response.send_message(f'🔮 Online • Alert channel private: {secure(ch)} • Auto timeout: {yes("AUTO_TIMEOUT")} • Auto lockdown: {yes("AUTO_LOCKDOWN")} • Blocked domains: {len(BLOCKED)}',ephemeral=True)
@group.command(description='Review recent detection events')
async def history(i:discord.Interaction):
    if not staff(i.user): return await i.response.send_message('Staff only.',ephemeral=True)
    rows=db.execute('SELECT ts,kind,member,detail FROM events ORDER BY id DESC LIMIT 8').fetchall()
    msg='\n'.join(f'<t:{t}:R> • {k} • ID {m} • {d}' for t,k,m,d in rows)
    await i.response.send_message((msg or 'No recent events.')[:1900],ephemeral=True)
@group.command(name='lock',description='Temporarily disable default-role sending in the configured channel')
async def lock_channel(i:discord.Interaction):
    if not isinstance(i.user,discord.Member) or not i.user.guild_permissions.administrator: return await i.response.send_message('Administrator only.',ephemeral=True)
    await i.response.defer(ephemeral=True)
    await i.followup.send(await lockdown(i.guild,True),ephemeral=True)
@group.command(name='unlock',description='Restore the configured channel permission')
async def unlock_channel(i:discord.Interaction):
    if not isinstance(i.user,discord.Member) or not i.user.guild_permissions.administrator: return await i.response.send_message('Administrator only.',ephemeral=True)
    await i.response.defer(ephemeral=True)
    await i.followup.send(await lockdown(i.guild,False),ephemeral=True)
bot.tree.add_command(group,guild=guild_obj)
if __name__=='__main__':
    if not GUILD or not ALERT or not STAFF or GUILD in STAFF: raise SystemExit('Set GUILD_ID, ALERT_CHANNEL_ID and STAFF_ROLE_IDS.')
    bot.run(os.environ['DISCORD_TOKEN'])
