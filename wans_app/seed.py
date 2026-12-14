import json
from pathlib import Path
from datetime import datetime, timedelta, timezone
from copy import deepcopy


def defaults(config_dir=None):
    directory = Path(config_dir).expanduser().resolve() if config_dir else (Path(__file__).resolve().parents[1] / 'config')
    config = json.loads((directory / 'defaults.json').read_text(encoding='utf-8'))
    for agent in config['agents']:
        if 'prompt_file' in agent:
            agent['prompt'] = (directory / agent.pop('prompt_file')).read_text(encoding='utf-8').rstrip('\n')
    return config


def now(minutes=0):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


def initial(config_dir=None):
    config = defaults(config_dir)
    agents = config['agents']
    template = config['templates'][0]
    steps = template['steps']
    projects = [dict(id='demo',name='Wans',prefix='WANS',repo='~/code/wans',base='main',demo=True,instructions='')]
    entries = [
        (48,'为审批节点增加批注与打回记录',4,'waiting_approval',8),
        (47,'优化多 Agent 会话的上下文交接策略',1,'waiting_approval',24),
        (46,'支持按 Commit 查看文件变更',3,'running',37),
        (45,'接入 Harness 进程的用量采集',2,'running',52),
        (44,'实现工作流模板快照与版本隔离',0,'running',95),
        (43,'增加工作区残留分支清理入口',2,'blocked',150),
        (42,'为角色配置增加专属 Skills',0,'todo',180),
        (41,'支持项目级默认基准分支',5,'done',240),
        (40,'补充审批事件的状态校验',5,'done',1650),
        (39,'展示会话恢复时的模型标识',5,'done',2990),
        (38,'增加 Issue 账单聚合接口',5,'done',3120),
        (37,'优化任务列表的键盘导航',0,'todo',4800)]
    issues=[]
    for num,title,idx,status,mins in entries:
        events=[]
        for k in range(idx + (status=='done')):
            st=steps[k]
            agent=next((a for a in agents if a['id']==st['agent']),{})
            msg=['已梳理当前实现和验收条件，建议先补齐数据结构，再接入界面并验证主要流程。','方案已通过，可以开始执行。','已完成实现与本地验证，改动已提交到任务分支。','已审查变更，主要流程符合验收条件，建议人工复核边界处理。','人工验收已通过。','示例交付已完成。'][k]
            events.append(dict(step=k,kind='message',text=msg,at=now(mins+idx-k),agent=st['agent'],harness=agent.get('harness',''),model=agent.get('model',''),input=3800+num*8 if agent else 0,cached=1800 if agent else 0,output=780 if agent else 0,duration=39 if agent else 0))
        if status=='blocked':
            events.append(dict(step=idx,kind='error',text='Harness 进程已退出，等待重试。',at=now(mins)))
        issues.append(dict(id=f'WANS-{num}',project='demo',title=title,request='完成「'+title+'」，覆盖正常流程、异常反馈与状态恢复。',status=status,idx=idx,template=deepcopy(template),events=events,created=now(mins+240),updated=now(mins),work_mode='workspace',branch=f'wans/wans-{num}',base='main',workspace='cleaned' if status=='done' else 'active' if status!='todo' else '',path='',parent='',priority='普通',sessions={},turns=len(events)))
    return dict(projects=projects,agents=agents,templates=config['templates'],issues=issues,paused=False,limit=3)


def add_demo_discussion(issue):
    """Upgrade only the untouched sample conversation, preserving user activity."""
    if (issue['id'] != 'WANS-48' or issue['project'] != 'demo' or
        issue['status'] != 'waiting_approval' or issue['idx'] != 4):
        return False
    events = issue['events']
    if len(events) != 4 or [e['kind'] for e in events] != ['message'] * 4 or [e['step'] for e in events] != list(range(4)):
        return False
    original = events[0]
    end = datetime.fromisoformat(original['at'])
    def sample(run, seconds_before, ms, kind, text, **extra):
        at = end - timedelta(seconds=seconds_before, milliseconds=-ms)
        return dict(step=0, kind=kind, text=text, at=at.isoformat(),
                    agent=original['agent'], harness=original['harness'], model=original['model'],
                    run_id=run, elapsed_ms=ms, sample=True, **extra)
    question = '审批被多次打回时，需要保留之前每一轮的批注吗？'
    answer = '需要。请按时间顺序保留每轮批注和处理结果。'
    run = 'sample-plan'
    events[:1] = [
        sample('sample-question', 80, 0, 'run_start', '开始执行'),
        sample('sample-question', 80, 6000, 'run_end', question),
        dict(step=0,kind='answer',at=(end-timedelta(seconds=50)).isoformat(),text=answer,question=question),
        sample(run, 39, 0, 'run_start', '开始执行'),
        sample(run, 39, 2900, 'message', '先核对任务分支，再整理审批记录的验收条件。'),
        sample(run, 39, 5400, 'tool_start', 'git status --short', call_id='status', tool_name='执行命令'),
        sample(run, 39, 5800, 'tool', '工作区干净', call_id='status'),
        dict(original, run_id=run, elapsed_ms=39000, sample=True),
        sample(run, 39, 39000, 'run_end', original['text']),
    ]
    return True
