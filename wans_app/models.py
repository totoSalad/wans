import json
import os
import signal
import subprocess
from pathlib import Path

from .harness import executable


def list_models(harness):
    commands = {
        'codex': ['debug', 'models'],
        'antigravity': ['models'],
        'dsh': ['--profile', 'headless', '--patch',
                str(Path(__file__).with_name('dsh_catalog') / 'models.yml')],
    }
    if harness not in commands:
        raise ValueError('请选择有效的 Harness')
    binary = executable(harness)
    if not binary:
        raise ValueError(f'本机未安装 {harness} CLI')
    with subprocess.Popen([binary, *commands[harness]], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, errors='replace', start_new_session=True) as process:
        try:
            output, _ = process.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.communicate()
            raise ValueError(f'{harness} 模型列表请求超时，请重试') from None
        if process.returncode:
            raise ValueError(f'{harness} 模型列表获取失败，请检查 CLI 登录状态和网络后重试')

    if harness == 'antigravity':
        models = [line.split('\t', 1)[0] for line in output.splitlines() if '\t' in line]
    else:
        try:
            catalog = json.loads(output)
            models = ([row['slug'] for row in catalog['models'] if row.get('visibility', 'list') == 'list']
                      if harness == 'codex' else catalog)
            if not isinstance(models, list) or not all(isinstance(m, str) for m in models):
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ValueError(f'{harness} 返回了无法识别的模型列表') from None
    return list(dict.fromkeys(m.strip() for m in models if m.strip()))
