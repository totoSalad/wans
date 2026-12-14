import json
import sqlite3
import time
import threading
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile
from .seed import add_demo_discussion, initial, now
from . import artifacts


class Store:
    def __init__(self, root, config_dir=None):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.config_dir = Path(config_dir).expanduser().resolve() if config_dir else (Path(__file__).resolve().parents[1] / 'config')
        self.config_path = self.config_dir / 'defaults.json'
        self.lock = threading.RLock()
        self.changed = threading.Condition(self.lock)
        self.rev = int(time.time() * 1000)
        self.db = sqlite3.connect(self.root / 'wans.sqlite3', check_same_thread=False)
        self.db.execute('pragma journal_mode=WAL')
        self.db.execute('create table if not exists records (group_name text,key text,body text,primary key(group_name,key))')
        self.db.execute('create table if not exists settings (id integer primary key, body text)')
        self._watched_prompt_files = []
        self._config_fingerprint = ()

        row = self.db.execute('select body from settings where id=1').fetchone()
        if row:
            self.data = json.loads(row[0])
            for group in ('projects', 'issues'):
                self.data[group] = [json.loads(r[0]) for r in self.db.execute('select body from records where group_name=? order by rowid', (group,))]
            for issue in self.data['issues']:
                if issue['status'] == 'running' and not self.get('projects', issue['project'])['demo']:
                    issue['status'] = 'blocked'
                    issue['events'].append(dict(step=issue['idx'], kind='error', text='Daemon 已重启，请重试当前节点。', at=now()))
                    self.save('issues', issue)
        else:
            self.data = initial(config_dir=self.config_dir)
            self.data['file_handoffs_v1'] = True
            for issue in self.data['issues']:
                if issue['idx'] > 0:
                    step = issue['template']['steps'][0]
                    files = {name: '# ' + issue['title'] + '\n\n' + issue['request'] for name in step['outputs']}
                    artifacts.save_outputs(self.root, issue, step, json.dumps({'artifacts': files}), step_index=0)
            for group in ('projects', 'issues'):
                for obj in self.data[group]:
                    self.save(group, obj)
            self.settings()

        with self.lock:
            self._load_definitions()

        # Example rates are illustrative and apply only to the built-in sample project.
        for issue in self.data['issues']:
            if issue['project'] != 'demo':
                continue
            dirty = add_demo_discussion(issue)
            for event in issue['events']:
                if event.get('input') and 'cost' not in event:
                    cached = event.get('cached', 0)
                    event['cost'] = (event['input'] - .75 * cached + 4 * event.get('output', 0)) / 1e6
                    event['saved'] = .75 * cached / 1e6
                    dirty = True
            if dirty:
                self.save('issues', issue)

    def _definition_fingerprint(self, prompt_paths=None):
        paths = [self.config_path]
        prompts_dir = self.config_dir / 'prompts'
        if prompts_dir.is_dir():
            paths.extend(sorted(prompts_dir.glob('*.md')))
        extra = self._watched_prompt_files if prompt_paths is None else prompt_paths
        for path in extra:
            if path not in paths:
                paths.append(path)
        entries = []
        for path in paths:
            try:
                st = path.stat()
                entries.append((str(path), st.st_mtime_ns, st.st_size))
            except FileNotFoundError:
                entries.append((str(path), None, None))
        return tuple(entries)

    def _load_definitions(self):
        raw = json.loads(self.config_path.read_text(encoding='utf-8'))
        for group in ('agents', 'templates'):
            items = raw.get(group)
            if not isinstance(items, list) or len({item['id'] for item in items}) != len(items):
                raise ValueError(f'平台配置 {self.config_path} 的 {group} 列表无效或 ID 重复')
        avatars = {
            key: json.loads(body)
            for key, body in self.db.execute("select key, body from records where group_name='avatars'")
        }
        agents = []
        prompt_paths = []
        for item in raw['agents']:
            agent = deepcopy(item)
            prompt_file = agent.pop('prompt_file', '')
            if prompt_file:
                path = self.config_dir / prompt_file
                prompt_paths.append(path)
                agent['prompt'] = path.read_text(encoding='utf-8').rstrip('\n')
            avatar = avatars.get(agent['id'])
            if avatar:
                agent.update(avatar)
            agents.append(agent)
        self._watched_prompt_files = prompt_paths
        self.data['agents'] = agents
        self.data['templates'] = deepcopy(raw['templates'])
        self._config_fingerprint = self._definition_fingerprint(prompt_paths)

    def _sync_definitions(self):
        with self.lock:
            if self._definition_fingerprint() != self._config_fingerprint:
                self._load_definitions()

    @staticmethod
    def _write_atomic(path, body):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = NamedTemporaryFile(dir=path.parent, prefix=f'.{path.name}-', delete=False)
        tmp_path = Path(tmp.name)
        try:
            with tmp:
                tmp.write(body)
            tmp_path.replace(path)
        finally:
            tmp_path.unlink(missing_ok=True)

    def save_definition(self, group, record, *, create):
        with self.changed, self.db:
            self.db.execute('begin immediate')
            self._sync_definitions()
            raw = json.loads(self.config_path.read_text(encoding='utf-8'))
            records = list(raw[group])
            if group == 'agents':
                rec = deepcopy(record)
                if 'avatar_image' in rec:
                    avatar_data = {
                        'avatar_image': rec.pop('avatar_image'),
                        'avatar_version': rec.pop('avatar_version', ''),
                    }
                    if avatar_data['avatar_image']:
                        self.db.execute(
                            'insert into records values(?,?,?) on conflict(group_name,key) do update set body=excluded.body',
                            ('avatars', rec['id'], json.dumps(avatar_data, ensure_ascii=False)),
                        )
                    else:
                        self.db.execute("delete from records where group_name='avatars' and key=?", (rec['id'],))
                else:
                    rec.pop('avatar_version', None)
                if create:
                    if any(item['id'] == rec['id'] for item in records):
                        raise ValueError('角色 ID 已存在')
                    old_raw = {}
                else:
                    old_raw = next((item for item in records if item['id'] == rec['id']), None)
                    if old_raw is None:
                        raise ValueError('找不到指定记录')
                prompt_file = old_raw.get('prompt_file') or f"prompts/{rec['id']}.md"
                prompt_text = str(rec.pop('prompt', '')).rstrip('\n')
                self._write_atomic(
                    self.config_dir / prompt_file,
                    (prompt_text + '\n' if prompt_text else '').encode('utf-8'),
                )
                stored = {**old_raw, **rec, 'prompt_file': prompt_file}
                stored.pop('prompt', None)
                if create:
                    records.append(stored)
                else:
                    records[records.index(old_raw)] = stored
            else:
                if create:
                    records.append(deepcopy(record))
                else:
                    old_raw = next((item for item in records if item['id'] == record['id']), None)
                    if old_raw is None:
                        raise ValueError('找不到指定记录')
                    records[records.index(old_raw)] = {**old_raw, **deepcopy(record)}
            raw[group] = records
            self._write_atomic(
                self.config_path,
                (json.dumps(raw, ensure_ascii=False, indent=2) + '\n').encode('utf-8'),
            )
            self._load_definitions()
            self.rev += 1
            self.changed.notify_all()

    def settings(self):
        with self.lock, self.db:
            self.db.execute('insert or replace into settings values(1,?)', (json.dumps({k: v for k, v in self.data.items() if not isinstance(v, list)}),))
            self.rev += 1
            self.changed.notify_all()

    def save(self, group, obj):
        with self.lock, self.db:
            self.db.execute('insert into records values(?,?,?) on conflict(group_name,key) do update set body=excluded.body', (group, obj['id'], json.dumps(obj, ensure_ascii=False)))
            self.rev += 1
            self.changed.notify_all()

    def add(self, group, obj):
        self.data[group].append(obj)
        self.save(group, obj)

    def get(self, group, key):
        if group in ('agents', 'templates'):
            self._sync_definitions()
        for item in self.data[group]:
            if item['id'] == key:
                return item
        raise ValueError('找不到指定记录')

    def view(self):
        with self.lock:
            self._sync_definitions()
            data = deepcopy(self.data)
            for agent in data['agents']:
                agent.pop('avatar_image', None)
            for issue in data['issues']:
                issue.pop('archive', None)
                issue.pop('sessions', None)
            return data
