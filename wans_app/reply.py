"""Separate the agent's visible message from the terminal Wans control block."""
import json
from dataclasses import dataclass, field

MARKER = '---system response---'


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f'重复的 JSON 字段：{key}')
        obj[key] = value
    return obj


def invalid_number(value):
    raise ValueError(f'无效的 JSON 数字：{value}')


@dataclass
class Reply:
    text: str
    control: dict = field(default_factory=dict)
    legacy: bool = False
    run_id: str = ''


def parse(raw):
    lines = raw.strip().splitlines()
    markers = [idx for idx, line in enumerate(lines) if line.strip() == MARKER]
    if markers:
        if len(markers) != 2 or markers[1] != len(lines) - 1:
            raise ValueError('system response 必须是位于正文末尾的一对标记')
        try:
            control = json.loads('\n'.join(lines[markers[0]+1:markers[1]]),
                                 object_pairs_hook=unique_object, parse_constant=invalid_number)
        except ValueError as exc:
            raise ValueError('system response 需要合法 JSON：'+str(exc)) from exc
        if not isinstance(control, dict):
            raise ValueError('system response 必须为 JSON 对象')
        if 'artifacts' in control:
            raise ValueError('请通过 Wans 写入产物，system response 仅接收控制字段')
        return Reply('\n'.join(lines[:markers[0]]).strip(), control)

    # Accept the old whole-message JSON envelope from existing local configurations.
    try:
        payload = json.loads(raw.strip().removeprefix('```json').removesuffix('```'))
    except ValueError:
        payload = None
    if isinstance(payload, dict) and any(k in payload for k in ('artifacts', 'jump', 'delegate', 'review', 'question')):
        return Reply(raw, payload, legacy=True)
    return Reply(raw)
