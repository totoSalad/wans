"""Text file handoffs owned by an issue, outside its Git worktree."""
import json
import subprocess
import sys
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from uuid import uuid4


def file_names(values):
    if not isinstance(values, list):
        raise ValueError('交接文件必须是路径列表')
    names = []
    for raw in values:
        if not isinstance(raw, str):
            raise ValueError('交接文件名无效')
        name = raw.strip()
        path = PurePosixPath(name)
        if (not path.parts or path.is_absolute() or '..' in path.parts or
                '.git' in path.parts or '\\' in name or any(ord(c) < 32 for c in name)):
            raise ValueError('请使用相对文件路径：' + name)
        name = str(path)
        if name in names or any(name.startswith(n+'/') or n.startswith(name+'/') for n in names):
            raise ValueError('交接文件路径重复或冲突：' + name)
        names.append(name)
    return names


def existing_file(root, name):
    base = Path(root).resolve()
    file = (base / name).resolve()
    if not file.is_relative_to(base) or not file.is_file():
        raise ValueError('缺少依赖文件：' + name)
    return file


def read_text(root, name):
    return text_content(existing_file(root, name), name)


def text_content(file, name):
    try:
        return file.read_text(encoding='utf-8')
    except UnicodeDecodeError as exc:
        raise ValueError('交接文件需要 UTF-8 文本：' + name) from exc


def artifact_root(root, issue):
    return root / 'artifacts' / issue['project'] / issue['id']


def artifact_path(root, issue, name):
    file_names([name])
    entry = issue.get('artifacts', {}).get(name)
    if not entry:
        raise ValueError('找不到任务产物：' + name)
    base = artifact_root(root, issue).resolve()
    version = (base / entry['version']).resolve()
    if version.parent != base:
        raise ValueError('任务产物目录无效')
    return existing_file(version, name)


def content(root, issue, name):
    return text_content(artifact_path(root, issue, name), name)


def open_in_vscode(path):
    command = (['/usr/bin/open', '-b', 'com.microsoft.VSCode'] if sys.platform == 'darwin'
               else ['code', '--reuse-window'])
    try:
        subprocess.run([*command, str(path)], check=True, timeout=15,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError('无法打开 VS Code，请确认已安装' +
                         ('。' if sys.platform == 'darwin' else '且 code 命令可用。')) from exc


def inputs(root, issue, step):
    parts = []
    for name in file_names(step.get('inputs', [])):
        if name in issue.get('artifacts', {}):
            value = content(root, issue, name)
        elif issue.get('path'):
            value = read_text(issue['path'], name)
        else:
            raise ValueError('缺少依赖文件：' + name)
        parts.append('依赖文件 ' + name + '\n' + value)
    return parts


def save_outputs(root, issue, step, result, step_index=None):
    names = file_names(step.get('outputs', []))
    if not names:
        return
    try:
        payload = json.loads(result.strip().removeprefix('```json').removesuffix('```').strip())
        files = payload['artifacts']
        if not isinstance(files, dict) or set(files) != set(names):
            raise ValueError()
        for name in names:
            if not isinstance(files[name], str) or not files[name].strip():
                raise ValueError()
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError('节点未按约定交付非空文件：' + '、'.join(names)) from exc
    store_files(root, issue, files, issue['idx'] if step_index is None else step_index)


def store_files(root, issue, files, step_index, cycle=None):
    names = file_names(list(files))
    base = artifact_root(root, issue)
    base.mkdir(parents=True, exist_ok=True)
    version = uuid4().hex
    with TemporaryDirectory(dir=base) as temp:
        staging = Path(temp) / 'files'
        for name, value in files.items():
            target = staging / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(value, encoding='utf-8')
        staging.rename(base / version)
    manifest = issue.setdefault('artifacts', {})
    for name in names:
        manifest[name] = dict(version=version, step=step_index)
        if cycle:
            manifest[name]['cycle'] = cycle
