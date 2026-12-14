import json
import shutil
import subprocess
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wans_app import artifacts, routing, reply
from wans_app.engine import Engine
from wans_app.repository import git
from wans_app.store import Store


def message(text, **control):
    return f'{text}\n{reply.MARKER}\n{json.dumps(control, ensure_ascii=False)}\n{reply.MARKER}'


def write_file(prompt, name, text, check=True):
    line = next(l for l in prompt.splitlines() if l.startswith('本轮产物写入命令：'))
    cmd = shlex.split(line.split('：', 1)[1].split(' <文件名>', 1)[0])
    return subprocess.run([*cmd, name], input=text, text=True, capture_output=True, check=check)


class NodeHandoffs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        git(self.repo, 'init', '-qb', 'main')
        git(self.repo, 'config', 'user.name', 'Wans Test')
        git(self.repo, 'config', 'user.email', 'test@example.invalid')
        git(self.repo, 'commit', '--allow-empty', '-qm', 'test: initial')
        remote = self.root / 'origin.git'
        git(self.root, 'init', '--bare', str(remote))
        git(self.repo, 'remote', 'add', 'origin', str(remote))
        git(self.repo, 'push', '-u', 'origin', 'main')
        self.config_dir = self.root / 'config'
        shutil.copytree(Path(__file__).resolve().parents[1] / 'config', self.config_dir)
        self.db = Store(self.root / 'data', config_dir=self.config_dir)
        self.addCleanup(self.db.db.close)
        self.engine = Engine(self.db)
        project = self.engine.action('project', {'name': 'Test', 'repo': str(self.repo), 'base': 'main'})
        key = self.engine.action('issue', dict(project=project, template='standard', title='测试', request='实现需求'))
        self.issue = self.db.get('issues', key)

    def action(self, op, status, **data):
        key = self.issue['id']
        self.engine.action(op, dict(id=key, **data))
        with self.db.changed:
            self.assertTrue(self.db.changed.wait_for(lambda: key not in self.engine.jobs, 12))
        self.assertEqual(status, self.issue['status'], self.issue['events'][-1])

    def test_fresh_sessions_files_diff_and_retry(self):
        calls = []
        versions = iter(['第一版规格', '第二版规格'])
        def answer(agent, path, prompt, session, timeout, stop, emit):
            calls.append((agent['id'], agent['harness'], agent['model'], prompt, session, path))
            if agent['id'] == 'planner':
                emit('tool', '上游私有工具日志')
                write_file(prompt, '需求文档.md', next(versions))
                result = message('规格已更新', jump={'idx': 1})
            else:
                result = message('节点自己的交付摘要', jump={'idx': {'engineer':3,'reviewer':4,'git':6}[agent['id']]})
            if agent['id'] == 'engineer':
                (Path(path) / 'feature.txt').write_text('diff-marker')
                git(path, 'add', 'feature.txt')
                git(path, 'commit', '-qm', 'feat: implement')
            return result, 'previous-session', dict(input=10, cached=0, output=5, duration=1)
        with patch('wans_app.engine.harness.run', side_effect=answer):
            self.action('start', 'waiting_approval')
            self.action('reject', 'waiting_approval', step=1, text='补充细节')
            self.action('approve', 'waiting_approval', step=1)
            self.action('approve', 'done', step=4)
        self.assertTrue((self.repo / '.wans' / 'skills' / 'prd' / 'SKILL.md').is_file())
        self.assertTrue((self.repo / '.wans' / 'skills' / 'wans' / 'SKILL.md').is_file())
        self.assertIn('.wans/', (self.repo / '.git' / 'info' / 'exclude').read_text(encoding='utf-8'))
        self.assertEqual(git(self.repo, 'status', '--porcelain').stdout.strip(), '')
        self.assertEqual([c[:2] for c in calls], [
            ('planner','antigravity'),('planner','antigravity'),('engineer','antigravity'),
            ('reviewer','codex'),('git','dsh')])
        self.assertEqual([calls[2][2], calls[3][2]], ['gemini-4-hydrogen-high','gpt-6.2-astra'])
        self.assertEqual(len({c[5] for c in calls}), 1)
        self.assertTrue(all(c[4] is None and self.issue['branch'] in c[3] for c in calls))
        self.assertIn('补充细节', calls[1][3])
        self.assertIn('当前身份：主节点', calls[0][3])
        self.assertIn('默认不用带上 ---system response---', calls[0][3])
        self.assertNotIn('旧模板可用本轮跳步 CLI', calls[0][3])
        self.assertIn('.wans/skills/prd/SKILL.md', calls[0][3])
        self.assertIn('.wans/skills/wans/SKILL.md', calls[0][3])
        self.assertNotIn('# 需求判定与 PRD', calls[0][3])
        self.assertNotIn('## 产物写入', calls[0][3])
        prd = Path(__file__).resolve().parents[1] / 'skills' / 'prd'
        for ref in sorted((prd / 'references').glob('*.md')):
            self.assertNotIn(ref.read_text(encoding='utf-8'), calls[0][3])
        for call in calls[2:]:
            self.assertIn('.wans/skills/wans/SKILL.md', call[3])
            self.assertNotIn('.wans/skills/prd/SKILL.md', call[3])
            self.assertNotIn('# 需求判定与 PRD', call[3])
        for c in calls[2:4]:
            self.assertIn('第二版规格', c[3])
            self.assertNotIn('上游私有工具日志', c[3])
            self.assertNotIn('第一版规格', c[3])
        self.assertIn('+diff-marker', calls[3][3])
        self.assertNotIn('节点自己的交付摘要', calls[3][3])
        self.assertNotIn('diff-marker', calls[4][3])
        self.assertNotIn('第二版规格', calls[4][3])
        self.assertEqual(artifacts.content(self.db.root, self.issue, '需求文档.md'), '第二版规格')
        self.assertFalse((self.repo / '需求文档.md').exists())

    def test_question_answer_and_stage_scoped_runs(self):
        replies = ['支持哪些格式？', '需要导出吗？',
                   message('已确认 CSV，不需要导出',jump={'idx':1}), '已解释本阶段方案']
        prompts = []
        def respond(agent,path,prompt,session,timeout,stop,emit):
            self.assertIsNone(session)
            prompts.append(prompt)
            emit('tool_start','git status',call_id='abc',tool_name='command')
            emit('tool','clean',call_id='abc')
            if len(replies)==2:
                write_file(prompt, '需求文档.md', '使用 CSV，不导出')
            result = replies.pop(0)
            emit('message',result)
            return result,'unused',dict(input=3,output=2,cached=0,duration=1)

        with patch('wans_app.engine.harness.run',side_effect=respond):
            self.action('start','blocked')
            q=self.issue['awaiting_reply']
            self.assertNotIn('pending_question',self.issue)
            self.assertEqual(self.issue['idx'],0)
            with self.assertRaises(ValueError):
                self.engine.action('continue',dict(id=self.issue['id'],step=1,turn=q,text='无效'))
            self.action('continue','blocked',step=0,turn=q,text='CSV')
            with self.assertRaises(ValueError):
                self.engine.action('continue',dict(id=self.issue['id'],step=0,turn=q,text='重复'))
            self.action('continue','waiting_approval',step=0,turn=self.issue['awaiting_reply'],text='不导出')
            self.action('comment','waiting_approval',step=1,text='人工审批专属批注')
            self.action('comment','waiting_approval',step=0,agent='planner',text='解释范围')
        self.assertIn('CSV',prompts[2])
        self.assertIn('不导出',prompts[2])
        self.assertIn('解释范围',prompts[3])
        self.assertIn('当前身份：临时咨询',prompts[3])
        self.assertIn('不要附带 ---system response---',prompts[3])
        self.assertNotIn('jump.idx',prompts[3])
        self.assertNotIn('人工审批专属批注',prompts[3])
        self.assertEqual(self.issue['idx'],1)
        runs=[e for e in self.issue['events'] if e['kind']=='run_start']
        self.assertEqual(len({e['run_id'] for e in runs}),4)
        for start in runs:
            events=[e for e in self.issue['events'] if e.get('run_id')==start['run_id']]
            self.assertEqual({e['step'] for e in events},{0})
            self.assertEqual(events[-1]['kind'],'run_end')
            self.assertTrue(all(e['elapsed_ms']>=0 for e in events))
        self.assertEqual([e['step'] for e in self.issue['events'] if e['kind']=='comment' and not e.get('reply_to')],[1,0])

    def test_missing_and_custom_files(self):
        template = self.db.data['templates'][0]
        step = template['steps'][0]
        step.update(inputs=['docs/input.md'], outputs=['docs/结果.md','check.txt'])
        with patch('wans_app.engine.harness.run') as run:
            self.action('start', 'blocked')
            run.assert_not_called()
            work = Path(self.issue['path'])
            (work/'docs').mkdir()
            (work/'docs/input.md').write_text('repo-relative input')
            run.return_value = ('missing files', None, dict(input=2,cached=0,output=2,duration=1))
            self.action('start', 'blocked')
            self.assertIn('repo-relative input', run.call_args.args[2])
            self.assertNotIn('artifacts', self.issue)
            run.return_value = (json.dumps({'artifacts':{'docs/结果.md':'a','check.txt':'b'},'jump':{'idx':1}}), None,
                                dict(input=2,cached=0,output=2,duration=1))
            self.action('start','waiting_approval')
            self.assertEqual(artifacts.content(self.db.root,self.issue,'docs/结果.md'),'a')

    def test_cli_jump_then_rework_uses_normal_approval(self):
        step_names=['调研','检查方案','实现','复核','验收','交付']
        template=self.db.get('templates','standard')
        for step,name in zip(template['steps'],step_names):
            step['title']=name
        template['steps'][4]['reject']=0
        runs=[]
        def respond(agent,path,prompt,session,timeout,stop,emit):
            runs.append(agent['id'])
            reply_text=message('OK',jump={'idx':3 if agent['id']=='engineer' else 4})
            if agent['id']=='planner':
                self.assertIn('idx=0',prompt)
                self.assertIn('2=实现',prompt)
                self.assertNotIn('旧模板可用本轮跳步 CLI',prompt)
                write_file(prompt, '需求文档.md', '按当前方案实施')
                if len(runs)==1:
                    reply_text=message('直接进入实现', jump={'idx':2,'reason':'节点提示词选择此路径'})
                else:
                    reply_text=message('进入人工检查方案', jump={'idx':1})
            elif agent['id']=='engineer':
                self.assertIn('按当前方案实施',prompt)
            return reply_text,None,dict(input=1,cached=0,output=1,duration=1)
        with patch('wans_app.engine.harness.run',side_effect=respond):
            self.action('start','waiting_approval')
            self.assertEqual(runs,['planner','engineer','reviewer'])
            self.assertEqual(self.issue['idx'],4)
            self.assertEqual(set(self.issue['skipped']),{'1'})
            self.assertEqual(self.issue['skipped']['1']['reason'],'节点提示词选择此路径')
            self.assertFalse(any(e['kind']=='decision' for e in self.issue['events']))
            reopened=Store(self.db.root, config_dir=self.config_dir)
            self.assertEqual(reopened.get('issues',self.issue['id'])['skipped'],self.issue['skipped'])
            reopened.db.close()
            self.action('reject','waiting_approval',step=4,text='重新确认')
            self.assertEqual(self.issue['idx'],1)
            self.assertFalse(self.issue['skipped'])
            self.assertEqual(len([e for e in self.issue['events'] if e['kind']=='skipped']),1)

    def test_planner_decision_is_authoritative_after_valid_handoff(self):
        route = {'idx': 2, 'reason': '按本项目决策直接执行'}
        attempts = iter(['missing', 'draft', 'finish'])
        def respond(agent, path, prompt, *args):
            text = message('已处理', jump={'idx':3 if agent['id']=='engineer' else 4})
            if agent['id'] == 'planner':
                attempt = next(attempts)
                if attempt == 'missing':
                    text = message('有跳转但缺文件', jump=route)
                elif attempt == 'draft':
                    self.assertNotEqual(write_file(prompt,'../outside','拒绝',False).returncode,0)
                    write_file(prompt,'需求文档.md','第一版')
                    self.assertEqual(artifacts.content(self.db.root,self.issue,'需求文档.md'),'第一版')
                    text = message('一、需求规模判定：large，置信度 0.99。请确认目标页面。')
                else:
                    write_file(prompt,'需求文档.md','按已确认范围执行')
                    text = message('置信度 0.4。示例正文里有问号？', jump=route)
            elif agent['id'] == 'engineer':
                self.assertIn('按已确认范围执行', prompt)
            return text, None, dict(input=1, cached=0, output=1, duration=1)

        with patch('wans_app.engine.harness.run', side_effect=respond):
            self.action('start','blocked')
            self.assertNotIn('awaiting_reply',self.issue)
            self.assertEqual(self.issue['idx'],0)
            self.action('start','blocked')
            self.assertEqual(self.issue['idx'],0)
            self.assertNotIn('pending_question',self.issue)
            self.action('continue','waiting_approval',step=0,turn=self.issue['awaiting_reply'],text='确认')
        self.assertEqual(self.issue['idx'],4)
        self.assertEqual(self.issue['skipped']['1']['reason'],route['reason'])
        self.assertEqual([e['operation'] for e in self.issue['events'] if e['kind']=='artifact'],['生成','修改'])

    def test_system_response_is_only_a_terminal_json_object(self):
        for block in ('{', '[]', '{"jump":{},"jump":{}}','{"x":NaN}'):
            with self.subTest(block=block), self.assertRaises(ValueError):
                reply.parse('正文\n'+reply.MARKER+'\n'+block+'\n'+reply.MARKER)
        for text in ('正文\n'+reply.MARKER+'\n{}',message('正文')+'\n额外文本'):
            with self.assertRaises(ValueError):
                reply.parse(text)
        parsed=reply.parse(message('正文里也可以写 {"jump":{"idx":2}}', question='普通的附加字段'))
        self.assertNotIn('jump',parsed.control)
        self.assertTrue(parsed.text.startswith('正文'))

    def test_local_definitions_survive_restart_and_external_edits(self):
        self.assertFalse((self.db.root / 'config.json').exists())
        agent = self.db.get('agents', 'planner')
        self.engine.action('agent', {**agent, 'prompt': '按平台规则分流', 'skills': ''})
        template = self.db.get('templates', 'standard')
        self.engine.action('template', {**template, 'steps': template['steps'][2:3], 'name': '单步流程'})
        self.assertFalse((self.db.root / 'config.json').exists())
        self.assertEqual((self.config_dir / 'prompts' / 'planner.md').read_text(encoding='utf-8').strip(), '按平台规则分流')
        cfg = json.loads(self.db.config_path.read_text(encoding='utf-8'))
        planner_cfg = next(a for a in cfg['agents'] if a['id'] == 'planner')
        self.assertEqual(planner_cfg.get('prompt_file'), 'prompts/planner.md')
        self.assertNotIn('prompt', planner_cfg)

        # External edits to prompts/*.md and defaults.json live-reload without restarting Store
        (self.config_dir / 'prompts' / 'planner.md').write_text('# 外部热更新\n\n直接追问即可\n', encoding='utf-8')
        cfg['templates'][0]['name'] = '外部编辑的流程'
        self.db.config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        self.assertIn('外部热更新', self.db.get('agents', 'planner')['prompt'])
        self.assertEqual(self.db.view()['templates'][0]['name'], '外部编辑的流程')

        # Subsequent UI save succeeds cleanly against the latest disk state
        updated_agent = self.db.get('agents', 'planner')
        self.engine.action('agent', {**updated_agent, 'skills': 'prd'})
        reopened = Store(self.db.root, config_dir=self.config_dir)
        self.addCleanup(reopened.db.close)
        self.assertEqual(reopened.get('agents', 'planner')['skills'], 'prd')
        self.assertIn('外部热更新', reopened.get('agents', 'planner')['prompt'])
        self.assertEqual(reopened.get('templates', 'standard')['name'], '外部编辑的流程')
        self.assertEqual(len(reopened.get('templates', 'standard')['steps']), 1)
        self.assertEqual(len(reopened.get('issues', self.issue['id'])['template']['steps']), 6)

    def test_jump_over_multiple_nodes_and_validate_before_advancing(self):
        self.db.get('templates','standard')['steps'][0]['title']='自定义路由'
        responses=[
            {'jump':{'to':77},'artifacts':{'需求文档.md':'示例'}},
            {'jump':{'to':5}},
            {'jump':{'to':5},'artifacts':{'需求文档.md':'示例'}},
        ]
        def respond(*args):
            return json.dumps(responses.pop(0)),None,dict(input=1,cached=0,output=1,duration=1)
        with patch('wans_app.engine.harness.run',side_effect=respond) as runner:
            for _ in range(2):
                self.action('start','blocked')
                self.assertEqual(self.issue['idx'],0)
                self.assertNotIn('skipped',self.issue)
            self.action('start','waiting_approval')
            self.assertEqual(runner.call_count,3)
            self.assertEqual(self.issue['idx'],4)
            self.assertEqual(set(self.issue['skipped']),{'1','2','3'})
            skipped=[e['step'] for e in self.issue['events'] if e['kind']=='skipped']
            self.assertEqual(skipped,[1,2,3])

    def test_jump_target_is_a_unique_later_node(self):
        steps=[{'title':t} for t in ['一','二','二','四']]
        for target in ['二',0,1,False,5,'没有这个节点']:
            with self.subTest(target=target), self.assertRaises(ValueError):
                routing.destination(steps,0,{'to':target})
        self.assertEqual(routing.destination(steps,0,{'to':'3'}),(2,''))
        self.assertEqual(routing.destination(steps, 1, {'idx': 3}), (3, ''))
        for directive in [{'idx': 1}, {'idx': -1}, {'idx': 4}, {'idx': '3'},
                          {'idx': False}, {'idx': 2, 'to': 3}]:
            with self.subTest(directive=directive), self.assertRaises(ValueError):
                routing.destination(steps, 1, directive)
        with self.assertRaises(ValueError):
            routing.destination(steps,2,{'to':2})

    def test_empty_draft_and_file_boundaries(self):
        template = self.db.data['templates'][0]
        self.engine.action('template', {**template,'steps':[]})
        with self.assertRaisesRegex(ValueError,'模板为空'):
            self.engine.action('start',dict(id=self.issue['id']))
        for path in ('../outside','/etc/passwd','.git/config'):
            with self.assertRaises(ValueError):
                artifacts.file_names([path])

    def test_progressive_skills_isolation_and_starter_migration(self):
        # 1. Worktree .wans/skills isolation & .agents/skills override with progressive disclosure
        prompts = []
        def respond(agent, path, prompt, session, timeout, stop, emit):
            prompts.append(prompt)
            if agent['id'] == 'planner':
                if not prompts[1:]:
                    write_file(prompt, '需求文档.md', '已整理需求')
                    # Simulate modifying worktree's .wans/skills without affecting project or bundled skills
                    (Path(path) / '.wans' / 'skills' / 'prd' / 'SKILL.md').write_text('mutated', encoding='utf-8')
                    return '需要补充确认', None, dict(input=1, cached=0, output=1, duration=1)
                return '咨询回复', None, dict(input=1, cached=0, output=1, duration=1)

        planner = self.db.get('agents', 'planner')
        self.engine.action('agent', {**planner, 'skills': 'prd\ncustom'})
        with patch('wans_app.engine.harness.run', side_effect=respond):
            self.action('start', 'blocked')
            work = Path(self.issue['path'])
            custom_dir = work / '.agents' / 'skills' / 'custom'
            custom_dir.mkdir(parents=True)
            (custom_dir / 'SKILL.md').write_text(
                '---\nname: custom\ndescription: 项目自定义技能说明\n---\n\nBODY_SHOULD_NOT_LEAK\n',
                encoding='utf-8',
            )
            # Also add a read_only consultation (outputs=[]) to check terminal hint omission
            self.engine.action('comment', dict(id=self.issue['id'], step=0, agent='planner', text='仅咨询'))
            with self.db.changed:
                self.assertTrue(self.db.changed.wait_for(lambda: self.issue['id'] not in self.engine.jobs, 12))
        self.assertIn('.agents/skills/custom/SKILL.md', prompts[1])
        self.assertIn('项目自定义技能说明', prompts[1])
        self.assertNotIn('BODY_SHOULD_NOT_LEAK', prompts[1])
        self.assertIn('当前为只读节点', prompts[1])
        self.assertNotIn('终端仅用于执行本轮 Wans 产物写入命令', prompts[1])
        self.assertIn('终端仅用于执行本轮 Wans 产物写入命令', prompts[0])
        bundled_prd = (Path(__file__).resolve().parents[1] / 'skills' / 'prd' / 'SKILL.md').read_text(encoding='utf-8')
        repo_prd = (self.repo / '.wans' / 'skills' / 'prd' / 'SKILL.md').read_text(encoding='utf-8')
        self.assertNotEqual(repo_prd, 'mutated')
        self.assertEqual(repo_prd, bundled_prd)

    def test_multi_round_delegate_review_fix_and_untruncated_history(self):
        long_review_1 = 'FIRST_REVIEW_HEAD ' + ('x' * 5000) + ' FIRST_REVIEW_TAIL'
        long_fix_1 = 'FIRST_FIX_HEAD ' + ('y' * 5000) + ' FIRST_FIX_TAIL'
        long_review_2 = 'SECOND_REVIEW_HEAD ' + ('z' * 5000) + ' SECOND_REVIEW_TAIL'
        long_fix_2 = 'SECOND_FIX_HEAD ' + ('w' * 5000) + ' SECOND_FIX_TAIL'
        review_step_prompt = self.db.get('templates', 'standard')['steps'][3]['prompt']
        self.assertIn('delegate', review_step_prompt)

        seen = []
        reviewer_turns = 0
        engineer_collab_turns = 0

        def respond(agent, path, prompt, session, timeout, stop, emit):
            nonlocal reviewer_turns, engineer_collab_turns
            seen.append((agent['id'], prompt))
            if agent['id'] == 'planner':
                write_file(prompt, '需求文档.md', '完成校验')
                return message('跳过审批', jump={'idx': 2}), None, dict(input=1, cached=0, output=1, duration=1)
            if agent['id'] == 'engineer':
                if '协作 Agent' in prompt:
                    engineer_collab_turns += 1
                    self.assertNotIn(review_step_prompt, prompt)
                    if engineer_collab_turns == 1:
                        self.assertIn(long_review_1, prompt)
                        (Path(path) / 'app.py').write_text('fix1\n', encoding='utf-8')
                        git(path, 'add', 'app.py')
                        git(path, 'commit', '-qm', 'fix: round 1')
                        return long_fix_1, None, dict(input=1, cached=0, output=1, duration=1)
                    self.assertIn(long_fix_1, prompt)
                    self.assertIn(long_review_2, prompt)
                    (Path(path) / 'app.py').write_text('fix2\n', encoding='utf-8')
                    git(path, 'add', 'app.py')
                    git(path, 'commit', '-qm', 'fix: round 2')
                    return long_fix_2, None, dict(input=1, cached=0, output=1, duration=1)
                (Path(path) / 'app.py').write_text('initial\n', encoding='utf-8')
                git(path, 'add', 'app.py')
                git(path, 'commit', '-qm', 'feat: initial')
                return message('实现完成', jump={'idx': 3}), None, dict(input=1, cached=0, output=1, duration=1)
            if agent['id'] == 'reviewer':
                reviewer_turns += 1
                self.assertIn(review_step_prompt, prompt)
                if reviewer_turns == 1:
                    self.assertIn('剩余可委派 2/2 次', prompt)
                    self.assertIn('engineer（主程）', prompt)
                    return message(long_review_1, delegate='engineer', task='请修复第 1 个边界问题'), None, dict(input=1, cached=0, output=1, duration=1)
                if reviewer_turns == 2:
                    self.assertIn('剩余可委派 1/2 次', prompt)
                    self.assertIn(long_review_1, prompt)
                    self.assertIn(long_fix_1, prompt)
                    self.assertIn('+fix1', prompt)
                    return message(long_review_2, delegate='engineer', task='请修复第 2 个问题'), None, dict(input=1, cached=0, output=1, duration=1)
                self.assertIn('已达上限（2/2 次）', prompt)
                self.assertIn(long_review_1, prompt)
                self.assertIn(long_fix_1, prompt)
                self.assertIn(long_review_2, prompt)
                self.assertIn(long_fix_2, prompt)
                self.assertIn('+fix2', prompt)
                return message('两次修复均已复核通过', jump={'idx': 4}), None, dict(input=1, cached=0, output=1, duration=1)
            return message('跳过', jump={'idx': 6}), None, dict(input=1, cached=0, output=1, duration=1)

        with patch('wans_app.engine.harness.run', side_effect=respond):
            self.action('start', 'waiting_approval')

        self.assertEqual(self.issue['idx'], 4)
        self.assertEqual(reviewer_turns, 3)
        self.assertEqual(engineer_collab_turns, 2)
        delegations = self.issue.get('delegations', [])
        self.assertEqual(len(delegations), 2)
        self.assertEqual(delegations[0]['round'], 1)
        self.assertEqual(delegations[0]['task'], '请修复第 1 个边界问题')
        self.assertEqual(delegations[0]['reply'], long_fix_1)
        self.assertEqual(delegations[0]['status'], 'completed')
        self.assertEqual(delegations[1]['round'], 2)
        self.assertEqual(delegations[1]['reply'], long_fix_2)
        delegate_events = [e for e in self.issue['events'] if e['kind'] == 'delegate']
        self.assertEqual([e['round'] for e in delegate_events], [1, 2])
        self.assertEqual([e['to_agent'] for e in delegate_events], ['engineer', 'engineer'])

    def test_delegate_validation_limits_and_template_migration(self):
        template = self.db.get('templates', 'standard')
        with self.assertRaisesRegex(ValueError, '最大委派轮数'):
            self.engine.action('template', {**template, 'steps': [{**template['steps'][3], 'delegate_limit': 11}]})
        with self.assertRaisesRegex(ValueError, '不能将主负责 Agent 设为协作者'):
            self.engine.action('template', {**template, 'steps': [{**template['steps'][3], 'collaborators': ['reviewer']}]})

        saved_id = self.engine.action('template', {
            **template,
            'steps': [
                {**template['steps'][3], 'inputs': [], 'diff': False, 'delegate_limit': 1, 'collaborators': ['engineer'], 'retries': 2, 'reject': 2},
                {**template['steps'][4], 'reject': 0},
            ],
        })
        saved_steps = self.db.get('templates', saved_id)['steps']
        self.assertNotIn('retries', saved_steps[0])
        self.assertEqual(saved_steps[0]['reject'], 0)
        with self.assertRaisesRegex(ValueError, '打回目标必须在当前步骤之前'):
            self.engine.action('template', {
                **template,
                'steps': [
                    {**template['steps'][3], 'inputs': [], 'diff': False},
                    {**template['steps'][4], 'reject': 1},
                ],
            })
        key = self.engine.action('issue', dict(project=self.issue['project'], template='standard', title='委派校验', request='测试校验'))
        issue = self.db.get('issues', key)

        def run_case(responses, expected_error):
            def respond(*args):
                return responses.pop(0), None, dict(input=1, cached=0, output=1, duration=1)
            with patch('wans_app.engine.harness.run', side_effect=respond):
                self.engine.action('start', dict(id=key))
                with self.db.changed:
                    self.assertTrue(self.db.changed.wait_for(lambda: key not in self.engine.jobs, 12))
            self.assertEqual(issue['status'], 'blocked')
            self.assertIn(expected_error, issue['events'][-1]['text'])

        run_case([message('无效目标', delegate='代码审查官', task='修一下')], '无效的委派目标')
        run_case([message('缺任务', delegate='engineer', task='   ')], '缺少有效的 task')
        run_case([message('冲突', delegate='engineer', task='修', jump={'idx': 1})], '请完成委派后，在最终交付时指定跳转')
        run_case([
            message('第1次', delegate='engineer', task='请修改'),
            '已修改',
            message('第2次超限', delegate='engineer', task='继续改'),
        ], '最大委派轮数上限（1 轮）')

    def test_retry_reuses_original_user_input_and_history(self):
        prompts = []
        def respond(agent, path, prompt, *args):
            prompts.append(prompt)
            return '回复-'+str(len(prompts)), None, dict(input=1, cached=0, output=1, duration=1)
        with patch('wans_app.engine.harness.run', side_effect=respond):
            self.action('start', 'blocked')
            first = self.issue['awaiting_reply']
            self.action('continue', 'blocked', step=0, turn=first, text='原始用户输入 A')
            second = self.issue['awaiting_reply']
            self.action('continue', 'blocked', step=0, turn=second, text='后续用户输入 B')
            count = len(self.issue['events'])
            self.action('retry', 'blocked', run=second)
            self.assertIn('原始用户输入 A', prompts[-1])
            self.assertIn('回复-1', prompts[-1])
            self.assertNotIn('后续用户输入 B', prompts[-1])
            self.assertNotIn('回复-2', prompts[-1])
            self.assertGreater(len(self.issue['events']), count)
            replay = next(e for e in reversed(self.issue['events']) if e['kind']=='run_start')
            self.assertEqual(replay['retry_of'], second)
            self.action('retry', 'blocked', run=replay['run_id'])
            self.assertNotIn('后续用户输入 B', prompts[-1])
            self.assertNotIn('回复-4', prompts[-1])
            self.action('retry', 'blocked', run=first)
            self.assertNotIn('原始用户输入 A', prompts[-1])

    def test_retry_old_consultation_preserves_stage_and_readonly(self):
        calls = []
        def respond(agent, path, prompt, *args):
            calls.append((agent['permission'], prompt))
            return '解释结果', None, dict(input=1, cached=0, output=1, duration=1)
        with patch('wans_app.engine.harness.run', side_effect=respond):
            self.action('start', 'blocked')
            wait = self.issue['awaiting_reply']
            self.action('comment', 'blocked', step=0, agent='planner', text='原始咨询内容')
            start = next(e for e in reversed(self.issue['events']) if e['kind']=='run_start')
            start.pop('request')
            self.issue['idx'] = 1
            self.issue['status'] = 'waiting_approval'
            self.action('retry', 'waiting_approval', run=start['run_id'])
        self.assertEqual(self.issue['idx'], 1)
        self.assertEqual(self.issue['awaiting_reply'], wait)
        self.assertEqual(calls[-1][0], 'read_only')
        self.assertIn('原始咨询内容', calls[-1][1])
        self.assertIn('当前身份：临时咨询', calls[-1][1])
        self.assertNotIn('jump.idx', calls[-1][1])
        self.assertNotIn('本轮须交付产物', calls[-1][1])

    def test_retry_rewinds_lead_and_rejects_duplicate_or_archived_runs(self):
        def respond(agent, path, prompt, *args):
            write_file(prompt, '需求文档.md', '重新交付')
            return message('完成', jump={'idx':1}), None, dict(input=1, cached=0, output=1, duration=1)
        with patch('wans_app.engine.harness.run', side_effect=respond):
            self.action('start', 'waiting_approval')
            start = next(e for e in self.issue['events'] if e['kind']=='run_start')
            start.pop('request')
            self.issue['skipped'] = {'1': {'reason':'旧跳步'}}
            self.action('retry', 'waiting_approval', run=start['run_id'])
            self.assertEqual(self.issue['idx'], 1)
            self.assertNotIn('1', self.issue['skipped'])
        self.engine.jobs[self.issue['id']] = object()
        with self.assertRaises(ValueError):
            self.engine.action('retry', dict(id=self.issue['id'], run=start['run_id']))
        self.assertEqual(self.issue['idx'], 1)
        self.engine.jobs.clear()
        self.issue['status'] = 'done'
        with self.assertRaisesRegex(ValueError, '归档'):
            self.engine.action('retry', dict(id=self.issue['id'], run=start['run_id']))

    def test_edit_request_persists_and_rejects_stale_empty_or_archived_edits(self):
        self.engine.action('request', dict(id=self.issue['id'], request='更新后的需求', expected_request='实现需求'))
        saved = json.loads(self.db.db.execute("select body from records where group_name='issues' and key=?", (self.issue['id'],)).fetchone()[0])
        self.assertEqual(saved['request'], '更新后的需求')
        self.assertEqual(saved['events'][-1]['before'], '实现需求')
        with self.assertRaisesRegex(ValueError, '其他窗口'):
            self.engine.action('request', dict(id=self.issue['id'], request='过期编辑', expected_request='实现需求'))
        with self.assertRaises(ValueError):
            self.engine.action('request', dict(id=self.issue['id'], request='  ', expected_request='更新后的需求'))
        self.assertEqual(self.issue['request'], '更新后的需求')
        self.issue['status'] = 'done'
        with self.assertRaisesRegex(ValueError, '归档'):
            self.engine.action('request', dict(id=self.issue['id'], request='已归档编辑', expected_request='更新后的需求'))

    def test_edit_running_request_applies_next_turn_and_preserves_retry_input(self):
        prompts = []
        def respond(agent, path, prompt, *args):
            prompts.append(prompt)
            if len(prompts)==1:
                self.engine.action('request', dict(id=self.issue['id'], request='新版需求', expected_request='实现需求'))
            return '请继续', None, dict(input=1, cached=0, output=1, duration=1)
        with patch('wans_app.engine.harness.run', side_effect=respond):
            self.action('start', 'blocked')
            first = self.issue['awaiting_reply']
            self.assertIn('任务需求：实现需求', prompts[0])
            self.action('continue', 'blocked', step=0, turn=first, text='继续处理')
            self.assertIn('任务需求：新版需求', prompts[-1])
            self.action('retry', 'blocked', run=first)
            self.assertIn('任务需求：实现需求', prompts[-1])
            # Older runs without a request snapshot recover it from the edit history.
            original = next(e for e in self.issue['events'] if e.get('run_id')==first)
            original['request'].pop('task_request')
            self.action('retry', 'blocked', run=first)
            self.assertIn('任务需求：实现需求', prompts[-1])
            self.assertEqual(self.issue['request'], '新版需求')

    def test_single_step_git_template_runnable_without_approval(self):
        custom = self.engine.action('template', {
            'name': '无审批单步',
            'budget': 10,
            'steps': [{
                'title': 'Git 检查',
                'type': 'agent',
                'agent': 'git',
                'collaborators': [],
                'delegate_limit': 1,
                'prompt': '检查分支',
                'inputs': [],
                'outputs': [],
                'diff': False,
                'reject': 0,
                'timeout': 20,
            }],
        })
        saved = self.db.get('templates', custom)
        self.assertNotIn('delivery', saved['steps'][0])
        self.engine.runnable(saved)
        standard = self.db.get('templates', 'standard')
        self.assertEqual(standard['steps'][-1]['title'], '代码提交与交付')
        self.assertTrue(all('delivery' not in st for st in standard['steps']))


if __name__=='__main__':
    unittest.main()
