"""Pure detection helpers. No network requests or link visits."""
import re
from urllib.parse import urlsplit
from collections import deque

URL = re.compile(r'(?:https?://|www\.)[^\s<>]+', re.I)
INVITE = re.compile(r'(?:discord\.gg/|discord(?:app)?\.com/invite/)', re.I)
DEFAULT_BLOCK = {'discord-nitro-gift.com', 'discord-gift.net', 'discordnitro.com'}
OFFICIAL = {'discord.com', 'discord.gg', 'discordapp.com', 'discord.gift'}

def matches(host, domains):
    return any(host == d or host.endswith('.' + d) for d in domains)

def link_flags(content, blocked, trusted, block_invites=False):
    flags = set()
    if block_invites and INVITE.search(content):
        flags.add('Discord invite')
    for raw in URL.findall(content):
        try:
            u = urlsplit(raw if '://' in raw else 'https://' + raw)
            host = (u.hostname or '').lower().rstrip('.')
        except ValueError:
            flags.add('Malformed URL')
            continue
        if matches(host, trusted):
            continue
        if matches(host, blocked):
            flags.add('Configured blocked domain')
        if u.username or u.password:
            flags.add('URL with misleading user-info')
        if not matches(host, OFFICIAL) and ('discord' in host or 'nitro' in host):
            flags.add('Possible Discord impersonation')
        if 'xn--' in host:
            flags.add('Internationalized domain (review)')
    return flags

def record(queue: deque, now, window):
    while queue and queue[0] <= now - window:
        queue.popleft()
    queue.append(now)
    return len(queue)
