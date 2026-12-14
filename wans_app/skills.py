"""Skill discovery, progressive disclosure, and project/worktree syncing."""
from pathlib import Path
import shutil


def bundled_dir():
    return Path(__file__).resolve().parents[1] / 'skills'


def _strip_quotes(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1].strip()
    return value


def parse_metadata(skill_md):
    text = Path(skill_md).read_text(encoding='utf-8')
    lines = text.splitlines()
    name = Path(skill_md).parent.name
    description = ''
    body_start = 0

    if lines and lines[0].strip() == '---':
        end = next((idx for idx in range(1, len(lines)) if lines[idx].strip() == '---'), None)
        if end is not None:
            body_start = end + 1
            meta = {}
            current_key = None
            for raw in lines[1:end]:
                if not raw.strip() or raw.lstrip().startswith('#'):
                    continue
                if raw[0].isspace() and current_key:
                    meta[current_key] = (meta[current_key] + ' ' + raw.strip()).strip()
                    continue
                if ':' not in raw:
                    current_key = None
                    continue
                key, val = raw.split(':', 1)
                current_key = key.strip()
                val = val.strip()
                meta[current_key] = '' if val in ('|', '|-', '>', '>-') else _strip_quotes(val)
            if meta.get('name'):
                name = meta['name']
            if meta.get('description'):
                description = meta['description']

    if not description:
        for line in lines[body_start:]:
            stripped = line.strip()
            if not stripped or stripped.startswith('#'):
                continue
            description = stripped[:160]
            break
    return name, description


def sync_bundled(target_skills_dir, overwrite=False):
    target = Path(target_skills_dir)
    target.mkdir(parents=True, exist_ok=True)
    source_root = bundled_dir()
    if not source_root.is_dir():
        return
    for entry in sorted(source_root.iterdir()):
        if not entry.is_dir() or not (entry / 'SKILL.md').is_file():
            continue
        dest = target / entry.name
        if overwrite or not dest.exists():
            shutil.copytree(entry, dest, dirs_exist_ok=True)


def _parse_names(configured, always_include):
    names = []
    seen = set()
    raw_items = str(configured or '').replace(',', '\n').splitlines()
    for raw in [*raw_items, *always_include]:
        name = raw.strip()
        if not name or '/' in name or '\\' in name or name in ('.', '..') or name in seen:
            continue
        seen.add(name)
        names.append(name)
    return names


def resolve(worktree_path, configured, always_include=('wans',)):
    worktree = Path(worktree_path)
    entries = []
    for name in _parse_names(configured, always_include):
        candidates = [
            (worktree / '.agents' / 'skills' / name / 'SKILL.md', f'.agents/skills/{name}/SKILL.md'),
            (worktree / '.wans' / 'skills' / name / 'SKILL.md', f'.wans/skills/{name}/SKILL.md'),
        ]
        found = next(((file, rel) for file, rel in candidates if file.is_file()), None)
        if found:
            file, rel = found
            skill_name, description = parse_metadata(file)
            entries.append({'name': skill_name, 'description': description, 'path': rel})
        else:
            entries.append({'name': name, 'description': '', 'path': ''})
    return entries


def format_index(entries):
    if not entries:
        return ''
    lines = ['可用技能（渐进式披露：仅当本轮任务适用某项技能时，先用文件读取工具阅读对应 SKILL.md，再按需阅读其引用的参考文件）：']
    for entry in entries:
        name = entry['name']
        path = entry.get('path', '')
        desc = entry.get('description', '')
        head = f'- {name}（{path}）' if path else f'- {name}'
        lines.append(f'{head}：{desc}' if desc else head)
    return '\n'.join(lines)
