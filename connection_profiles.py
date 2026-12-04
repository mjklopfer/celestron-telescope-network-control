"""Named native AUX and WiFly routes for the Pi Bridge and optical dashboard."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import uuid

from setup_backend import validate_endpoint

TRANSPORTS = ('legacy-wifly', 'direct-aux')


def installed():
    host, port = validate_endpoint(os.getenv('CELESTRON_TELESCOPE_HOST', '192.168.1.231'),
                                   os.getenv('CELESTRON_TELESCOPE_PORT', '2000'), allow_loopback=True)
    transport = os.getenv('CELESTRON_TRANSPORT', 'legacy-wifly')
    if transport not in TRANSPORTS:
        raise ValueError('Unknown telescope transport')
    return dict(id='installed', name='Installed telescope', host=host, port=port,
                transport=transport, mac=None)


def polling_path(profile_id):
    if profile_id != 'installed' and uuid.UUID(hex=profile_id).hex != profile_id:
        raise ValueError('Unknown telescope profile ID')
    database = Path(os.getenv('CELESTRON_PROFILE_DB', '~/.cosmos90gt/connection-profiles.sqlite')).expanduser()
    return database.parent / ('bridge-polling-' + profile_id + '.json')


def save_polling(profile_id, values):
    from bridge_mode import background_read_settings
    path = polling_path(profile_id)
    if values is None:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        return
    required = set(background_read_settings())
    if not isinstance(values, dict) or set(values) != required:
        raise ValueError('Specify both polling switches and both intervals')
    settings = background_read_settings(**values)
    with tempfile.NamedTemporaryFile('w', dir=str(path.parent), delete=False) as out:
        tmp = out.name
        try:
            json.dump(settings, out)
        except BaseException:
            out.close()
            os.unlink(tmp)
            raise
    try:
        os.replace(tmp, str(path))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Profiles:
    def __init__(self, path):
        path = Path(path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=3)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS profiles (
                id TEXT PRIMARY KEY, name TEXT, host TEXT, port INTEGER, transport TEXT, mac TEXT,
                UNIQUE(host, port, transport));
            CREATE TABLE IF NOT EXISTS drafts (id TEXT PRIMARY KEY, payload TEXT);
            CREATE TABLE IF NOT EXISTS selection (singleton INTEGER PRIMARY KEY, id TEXT);
        """)

    def list(self):
        rows = [self.get('installed')] + [dict(row) for row in self.db.execute(
            "SELECT * FROM profiles WHERE id != 'installed' ORDER BY name")]
        for row in rows:
            draft = self.draft(row['id'])
            if draft:
                row['pending'] = draft
        return rows

    def draft(self, key):
        row = self.db.execute('SELECT payload FROM drafts WHERE id=?', (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def get(self, key):
        row = self.db.execute('SELECT * FROM profiles WHERE id=?', (key,)).fetchone()
        if row is None:
            if key == 'installed':
                return installed()
            raise ValueError('Unknown telescope profile')
        return dict(row)

    def active(self):
        row = self.db.execute('SELECT id FROM selection WHERE singleton=1').fetchone()
        return self.get(row[0] if row else 'installed')

    def write_profile(self, values):
        args = tuple(values[k] for k in ('name', 'host', 'port', 'transport', 'mac', 'id'))
        row = self.db.execute('UPDATE profiles SET name=?,host=?,port=?,transport=?,mac=? WHERE id=?', args)
        if not row.rowcount:
            self.db.execute('INSERT INTO profiles(name,host,port,transport,mac,id) VALUES (?,?,?,?,?,?)', args)

    def save(self, name, host, port, transport, mac=None, key=None):
        host, port = validate_endpoint(host, port, allow_loopback=True)
        name = name.strip()
        if not name or len(name) > 80 or transport not in TRANSPORTS:
            raise ValueError('Enter a telescope name and select a supported transport')
        from ipaddress import ip_address, ip_network
        if not (ip_address(host).is_private or ip_address(host) in ip_network('1.2.3.0/24')):
            raise ValueError('Select a local telescope endpoint')
        route = (host, port, transport)
        fields = ('host', 'port', 'transport')
        matches = [p for p in self.list() if tuple(p[f] for f in fields) == route]
        if key and matches and matches[0]['id'] != key:
            raise ValueError('Another saved profile already uses this endpoint and transport')
        old = self.get(key) if key else (matches[0] if matches else {})
        key = old.get('id') or uuid.uuid4().hex
        values = dict(id=key, name=name, host=host, port=port, transport=transport,
                      mac=mac if mac is not None or old.get('host') != host else old.get('mac'))
        with self.db:
            if key == self.active()['id'] and tuple(old[f] for f in fields) != route:
                self.db.execute('INSERT OR REPLACE INTO drafts VALUES (?,?)', (key, json.dumps(values)))
            else:
                self.write_profile(values)
                self.db.execute('DELETE FROM drafts WHERE id=?', (key,))
        return self.list()

    def select(self, key):
        profile = self.get(key)
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO selection VALUES (1,?)', (key,))
        return profile


def apply_profile(profiles, key):
    """The transient unit outlives the dashboard which requested the switch."""
    profiles.get(key)
    old = profiles.active()['id']
    draft = profiles.draft(key)
    before = profiles.db.execute('SELECT * FROM profiles WHERE id=?', (key,)).fetchone()
    ctl = ['systemctl', '--user']
    try:
        for unit in ('telescope-vision-dashboard', 'celestron-bridge'):
            subprocess.run(ctl + ['stop', unit], check=True, timeout=60)
        with profiles.db:
            if draft:
                profiles.write_profile(draft)
            profiles.db.execute('INSERT OR REPLACE INTO selection VALUES (1,?)', (key,))
        subprocess.run(ctl + ['start', 'celestron-bridge', 'telescope-vision-dashboard'], check=True, timeout=90)
        with profiles.db:
            profiles.db.execute('DELETE FROM drafts WHERE id=? AND payload=?', (key, json.dumps(draft)))
    except (OSError, sqlite3.Error, subprocess.SubprocessError):
        if draft:
            with profiles.db:
                if before is None:
                    profiles.db.execute('DELETE FROM profiles WHERE id=?', (key,))
                else:
                    profiles.write_profile(dict(before))
        profiles.select(old)
        subprocess.run(ctl + ['start', 'celestron-bridge', 'telescope-vision-dashboard'], timeout=90)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('route', 'list', 'discover', 'save', 'apply', 'polling', 'edit'))
    parser.add_argument('args', nargs='*')
    args = parser.parse_args()
    profiles = Profiles(os.getenv('CELESTRON_PROFILE_DB', '~/.cosmos90gt/connection-profiles.sqlite'))
    try:
        active = profiles.active()
        if args.action == 'route':
            print(active['id'], active['host'], active['port'], active['transport'])
        elif args.action == 'apply':
            apply_profile(profiles, *args.args)
        elif args.action == 'polling':
            key, payload = args.args
            if key != active['id'] or active['transport'] != 'legacy-wifly':
                raise ValueError('Select the active legacy WiFly telescope to adjust its polling')
            save_polling(key, json.loads(payload))
        elif args.action == 'edit':
            key, payload = args.args
            profiles.save(key=key, **json.loads(payload))
        elif args.action == 'save':
            profiles.save(*args.args)
        elif args.action == 'discover':
            from discover_modules import scan_modules
            # The scanner prints its diagnostic report. Keep stdout as the CLI's JSON channel.
            from contextlib import redirect_stdout
            import sys
            with redirect_stdout(sys.stderr):
                mode, port = args.args or ('auto', 2000)
                if mode not in ('auto', 'direct', 'infrastructure'):
                    raise ValueError('Select a valid discovery network')
                port = int(port)
                if not 1 <= port <= 65535:
                    raise ValueError('Enter a TCP port from 1 to 65535')
                result = scan_modules(timeout=15, mode=None if mode == 'auto' else mode, port=port, all_modules=True)
            from discover_modules import recommended_profile
            for module in result.get('matches', []):
                module['recommended_profile'] = recommended_profile(module)
            print(json.dumps({k: result.get(k) for k in ('matches','error','networks_checked','timed_out','no_match_reason')}))
        else:
            print(json.dumps(dict(active=active['id'], profiles=profiles.list())))
    finally:
        profiles.db.close()


if __name__ == '__main__':
    main()
