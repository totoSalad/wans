import json
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wans_app import repository as repo, reply
from wans_app.engine import Engine
from wans_app.repository import git
from wans_app.store import Store


def message(text, **control):
    return f'{text}\n{reply.MARKER}\n{json.dumps(control, ensure_ascii=False)}\n{reply.MARKER}'


def write_file(prompt, name, text):
    line = next(l for l in prompt.splitlines() if l.startswith('本轮产物写入命令：'))
    cmd = shlex.split(line.split('：', 1)[1].split(' <文件名>', 1)[0])
    return subprocess.run([*cmd, name], input=text, text=True, capture_output=True, check=True)


class WorkModesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        git(self.repo, 'init', '-qb', 'main')
        git(self.repo, 'config', 'user.name', 'Wans Test')
        git(self.repo, 'config', 'user.email', 'test@example.invalid')
        (self.repo / 'app.txt').write_text('v1\n', encoding='utf-8')
        git(self.repo, 'add', 'app.txt')
        git(self.repo, 'commit', '-qm', 'test: initial')
        remote = self.root / 'origin.git'
        git(self.root, 'init', '--bare', str(remote))
        git(self.repo, 'remote', 'add', 'origin', str(remote))
        git(self.repo, 'push', '-u', 'origin', 'main')
        self.config_dir = self.root / 'config'
        shutil.copytree(Path(__file__).resolve().parents[1] / 'config', self.config_dir)
        self.db = Store(self.root / 'data', config_dir=self.config_dir)
        self.addCleanup(self.db.db.close)
        self.engine = Engine(self.db)
        self.project = self.engine.action('project', {'name': 'Test', 'repo': str(self.repo), 'base': 'main'})

    def wait_issue(self, key, status):
        with self.db.changed:
            self.assertTrue(self.db.changed.wait_for(lambda: key not in self.engine.jobs, 12))
        issue = self.db.get('issues', key)
        self.assertEqual(status, issue['status'], issue['events'][-1])
        return issue

    def test_issue_creation_work_mode_validation_and_defaults(self):
        default_key = self.engine.action('issue', dict(project=self.project, template='standard', title='默认', request='需求'))
        default_issue = self.db.get('issues', default_key)
        self.assertEqual(default_issue['work_mode'], 'workspace')
        self.assertEqual(default_issue['branch'], 'wans/' + default_key.lower())
        self.assertEqual(default_issue['base'], 'main')

        direct_key = self.engine.action('issue', dict(
            project=self.project, template='standard', title='当前分支', request='需求', work_mode='current_branch'
        ))
        direct_issue = self.db.get('issues', direct_key)
        self.assertEqual(direct_issue['work_mode'], 'current_branch')
        self.assertEqual(direct_issue['branch'], '')
        self.assertEqual(direct_issue['base'], '')

        with self.assertRaisesRegex(ValueError, '无效的项目改动方式'):
            self.engine.action('issue', dict(
                project=self.project, template='standard', title='无效', request='需求', work_mode='unknown'
            ))

        # Legacy issues without work_mode default to workspace behavior
        legacy = {'id': 'LEGACY-1', 'work_mode': None}
        self.assertFalse(repo.is_direct_branch(legacy))
        self.assertFalse(repo.is_direct_branch({'id': 'LEGACY-2'}))

    def test_current_branch_full_workflow_with_dirty_start_and_interactive_delivery(self):
        git(self.repo, 'checkout', '-qb', 'feat/local')
        # Pre-existing uncommitted changes before starting the issue
        (self.repo / 'app.txt').write_text('v1\nwip-before\n', encoding='utf-8')
        (self.repo / 'wip_untracked.txt').write_text('keep me\n', encoding='utf-8')

        key = self.engine.action('issue', dict(
            project=self.project, template='standard', title='当前分支开发', request='直接在当前分支完成',
            work_mode='current_branch'
        ))
        issue = self.db.get('issues', key)

        prompts = []
        git_turns = 0

        def respond(agent, path, prompt, session, timeout, stop, emit):
            nonlocal git_turns
            prompts.append((agent['id'], path, prompt))
            self.assertEqual(Path(path).resolve(), self.repo.resolve())
            if agent['id'] == 'planner':
                write_file(prompt, '需求文档.md', '当前分支需求文档')
                return message('方案已整理', jump={'idx': 1}), None, dict(input=10, cached=0, output=5, duration=1)
            if agent['id'] == 'engineer':
                (Path(path) / 'app.txt').write_text('v1\nwip-before\nnew-feature\n', encoding='utf-8')
                (Path(path) / 'added.txt').write_text('added\n', encoding='utf-8')
                return message('编码完成', jump={'idx': 3}), None, dict(input=10, cached=0, output=5, duration=1)
            if agent['id'] == 'reviewer':
                self.assertIn('+new-feature', prompt)
                return message('审查通过', jump={'idx': 4}), None, dict(input=10, cached=0, output=5, duration=1)
            if agent['id'] == 'git':
                git_turns += 1
                if git_turns == 1:
                    git(path, 'add', 'app.txt', 'added.txt', 'wip_untracked.txt')
                    git(path, 'commit', '-qm', 'feat: direct branch changes')
                    return '已完成本地提交 feat: direct branch changes，当前分支为 feat/local。请指示需要 push 还是 cherry-pick 到哪个分支。', None, dict(input=10, cached=0, output=5, duration=1)
                if git_turns == 2:
                    self.assertIn('cherry-pick 到 main 并推送', prompt)
                    base_sha = self.db.get('issues', key)['base_sha']
                    git(path, 'checkout', '-q', 'main')
                    git(path, 'cherry-pick', base_sha + '..feat/local')
                    git(path, 'push', 'origin', 'main')
                    return '已通过 cherry-pick 迁移到 main 并推送，当前继续待命。', None, dict(input=10, cached=0, output=5, duration=1)
                self.assertIn('确认当前分支状态', prompt)
                return '当前位于 main，工作区干净，等待后续指令或手动关闭流程。', None, dict(input=10, cached=0, output=5, duration=1)
            raise AssertionError('unexpected agent ' + agent['id'])

        with patch('wans_app.engine.harness.run', side_effect=respond):
            self.engine.action('start', dict(id=key))
            issue = self.wait_issue(key, 'waiting_approval')
            self.assertEqual(issue['path'], str(self.repo.resolve()))
            self.assertEqual(issue['branch'], 'feat/local')
            self.assertEqual(issue['base'], 'feat/local')
            self.assertFalse((self.db.root / 'worktrees').exists())
            self.assertIn('当前分支：feat/local', prompts[0][2])

            self.engine.action('approve', dict(id=key, step=1, text=''))
            issue = self.wait_issue(key, 'waiting_approval')
            self.assertEqual(issue['idx'], 4)

            # First turn at git step commits and stands by awaiting user direction
            self.engine.action('approve', dict(id=key, step=4, text=''))
            issue = self.wait_issue(key, 'blocked')
            self.assertEqual(issue['idx'], 5)
            turn_id = issue.get('awaiting_reply')
            self.assertTrue(turn_id)
            git_prompt = prompts[-1][2]
            self.assertIn('直接在当前分支操作', git_prompt)
            self.assertIn('cherry-pick', git_prompt)
            self.assertIn('任务起始提交（base_sha）：', git_prompt)
            self.assertNotIn('Daemon 不会自动合并、推送或清理分支', git_prompt)

            # User instructs cherry-pick into main and push; git agent executes and stays standing by
            self.engine.action('continue', dict(id=key, step=5, turn=turn_id, text='请 cherry-pick 到 main 并推送'))
            issue = self.wait_issue(key, 'blocked')
            turn_id_2 = issue.get('awaiting_reply')
            self.assertTrue(turn_id_2)

            # Follow-up turn succeeds even after branch switched from feat/local to main
            self.engine.action('continue', dict(id=key, step=5, turn=turn_id_2, text='确认当前分支状态'))
            issue = self.wait_issue(key, 'blocked')

        # User manually closes workflow; current-branch mode archives and preserves branches
        self.engine.action('close', dict(id=key))
        issue = self.db.get('issues', key)
        self.assertEqual(issue['status'], 'cancelled')
        self.assertEqual(issue['workspace'], 'archived')
        self.assertEqual(issue['path'], '')
        self.assertTrue(issue.get('archive', {}).get('commits'))
        self.assertEqual(repo.current_branch(self.repo), 'main')
        self.assertEqual(git(self.repo, 'rev-list', '--merges', 'main').stdout.strip(), '')
        self.assertEqual(git(self.repo, 'rev-parse', '-q', '--verify', 'refs/heads/feat/local', check=False).returncode, 0)
        self.assertEqual(git(self.repo, 'rev-parse', '-q', '--verify', 'refs/heads/main', check=False).returncode, 0)
        self.assertIn('new-feature', (self.repo / 'app.txt').read_text(encoding='utf-8'))
        self.assertTrue((self.repo / 'wip_untracked.txt').is_file())
        self.assertEqual(git(self.repo, 'rev-parse', 'HEAD').stdout.strip(),
                         git(self.repo, 'ls-remote', '--heads', 'origin', 'refs/heads/main').stdout.split()[0])

    def test_workspace_mode_git_steward_cherry_pick_standby_and_manual_close(self):
        key = self.engine.action('issue', dict(
            project=self.project, template='standard', title='Worktree 线性迁移', request='完成后逐个 cherry-pick 到 main'
        ))
        prompts = []
        git_turns = 0

        def respond(agent, path, prompt, session, timeout, stop, emit):
            nonlocal git_turns
            prompts.append((agent['id'], path, prompt))
            if agent['id'] == 'planner':
                write_file(prompt, '需求文档.md', 'worktree 需求文档')
                return message('方案已整理', jump={'idx': 1}), None, dict(input=10, cached=0, output=5, duration=1)
            if agent['id'] == 'engineer':
                (Path(path) / 'app.txt').write_text('v1\npart1\n', encoding='utf-8')
                git(path, 'add', 'app.txt')
                git(path, 'commit', '-qm', 'feat: part 1')
                (Path(path) / 'part2.txt').write_text('part2\n', encoding='utf-8')
                return message('编码完成', jump={'idx': 3}), None, dict(input=10, cached=0, output=5, duration=1)
            if agent['id'] == 'reviewer':
                return message('审查通过', jump={'idx': 4}), None, dict(input=10, cached=0, output=5, duration=1)
            if agent['id'] == 'git':
                git_turns += 1
                if git_turns == 1:
                    git(path, 'add', 'part2.txt')
                    git(path, 'commit', '-qm', 'feat: part 2')
                    return '已提交 feat: part 2，当前工作区干净，等待确认目标分支。', None, dict(input=10, cached=0, output=5, duration=1)
                self.assertIn('迁移到 main 分支', prompt)
                issue_now = self.db.get('issues', key)
                git(self.repo, 'cherry-pick', issue_now['base_sha'] + '..' + issue_now['branch'])
                return '已将全部 commit 逐个 cherry-pick 到 main，继续待命。', None, dict(input=10, cached=0, output=5, duration=1)
            raise AssertionError('unexpected agent ' + agent['id'])

        with patch('wans_app.engine.harness.run', side_effect=respond):
            self.engine.action('start', dict(id=key))
            self.wait_issue(key, 'waiting_approval')
            self.engine.action('approve', dict(id=key, step=1, text=''))
            self.wait_issue(key, 'waiting_approval')
            self.engine.action('approve', dict(id=key, step=4, text=''))
            issue = self.wait_issue(key, 'blocked')

            self.assertEqual(issue['idx'], 5)
            git_prompt = prompts[-1][2]
            self.assertIn('独立工作区（worktree）', git_prompt)
            self.assertIn('项目基准分支：main', git_prompt)
            self.assertIn('任务起始提交（base_sha）：', git_prompt)
            self.assertIn('cherry-pick', git_prompt)
            self.assertNotIn('不要自行合并推送', git_prompt)

            turn_id = issue['awaiting_reply']
            self.engine.action('continue', dict(id=key, step=5, turn=turn_id, text='迁移到 main 分支'))
            issue = self.wait_issue(key, 'blocked')

        worktree_path = Path(issue['path'])
        branch = issue['branch']
        self.assertTrue(worktree_path.is_dir())
        self.assertEqual(git(self.repo, 'rev-parse', '-q', '--verify', 'refs/heads/' + branch, check=False).returncode, 0)
        self.assertEqual(git(self.repo, 'rev-list', '--merges', 'main').stdout.strip(), '')
        self.assertIn('part1', (self.repo / 'app.txt').read_text(encoding='utf-8'))
        self.assertEqual((self.repo / 'part2.txt').read_text(encoding='utf-8'), 'part2\n')

        # Manual close recognizes cherry-picked commits without requiring force confirm, and deletes worktree + temp branch
        self.engine.action('close', dict(id=key))
        closed = self.db.get('issues', key)
        self.assertEqual(closed['status'], 'cancelled')
        self.assertEqual(closed['workspace'], 'cleaned')
        self.assertEqual(closed['path'], '')
        self.assertFalse(worktree_path.exists())
        self.assertNotEqual(git(self.repo, 'rev-parse', '-q', '--verify', 'refs/heads/' + branch, check=False).returncode, 0)

        # Unmigrated worktree requires second confirmation before deleting
        unmerged_key = self.engine.action('issue', dict(
            project=self.project, template='standard', title='未迁移工作区', request='测试未迁移关闭确认'
        ))
        def unmigrated_planner(agent, path, prompt, *args):
            (Path(path) / 'unmerged.txt').write_text('only in branch\n', encoding='utf-8')
            git(path, 'add', 'unmerged.txt')
            git(path, 'commit', '-qm', 'feat: unmigrated')
            return '停留在当前节点', None, dict(input=1, cached=0, output=1, duration=1)
        with patch('wans_app.engine.harness.run', side_effect=unmigrated_planner):
            self.engine.action('start', dict(id=unmerged_key))
            unmerged = self.wait_issue(unmerged_key, 'blocked')
        unmerged_path = Path(unmerged['path'])
        unmerged_branch = unmerged['branch']
        with self.assertRaisesRegex(ValueError, '再次确认'):
            self.engine.action('close', dict(id=unmerged_key))
        self.assertTrue(unmerged_path.is_dir())
        self.engine.action('close', dict(id=unmerged_key, confirm=unmerged_key))
        self.assertFalse(unmerged_path.exists())
        self.assertNotEqual(git(self.repo, 'rev-parse', '-q', '--verify', 'refs/heads/' + unmerged_branch, check=False).returncode, 0)

    def test_current_branch_close_readonly_and_clean_are_safe(self):
        (self.repo / 'keep.txt').write_text('important uncommitted\n', encoding='utf-8')
        key = self.engine.action('issue', dict(
            project=self.project, template='standard', title='直接关闭', request='测试关闭与只读保护',
            work_mode='current_branch'
        ))

        def readonly_mutates(agent, path, prompt, session, timeout, stop, emit):
            (Path(path) / 'illegal.txt').write_text('oops', encoding='utf-8')
            return message('企图修改', jump={'idx': 1}), None, dict(input=1, cached=0, output=1, duration=1)

        with patch('wans_app.engine.harness.run', side_effect=readonly_mutates):
            self.engine.action('start', dict(id=key))
            issue = self.wait_issue(key, 'blocked')
        self.assertIn('只读节点产生了仓库改动', issue['events'][-1]['text'])
        (self.repo / 'illegal.txt').unlink()

        # Close without confirmation even with dirty repo; files and branch remain untouched
        self.engine.action('close', dict(id=key))
        issue = self.db.get('issues', key)
        self.assertEqual(issue['status'], 'cancelled')
        self.assertEqual(issue['workspace'], 'archived')
        self.assertEqual(issue['path'], '')
        self.assertTrue(any(f['name'] == 'keep.txt' for f in issue['archive']['all']))
        self.assertTrue((self.repo / 'keep.txt').is_file())
        self.assertEqual(repo.current_branch(self.repo), 'main')
        # repo.clean must be a safe no-op for direct-branch issues
        repo.clean(self.db.get('projects', self.project), {**issue, 'path': str(self.repo)}, force=True)
        self.assertTrue((self.repo / 'keep.txt').is_file())

    def test_current_branch_concurrency_guard_detached_head_and_skills_same_dir(self):
        # ensure_workspace_skills must not raise SameFileError when worktree == project repo
        repo.ensure_workspace_skills(self.repo, self.repo)

        k1 = self.engine.action('issue', dict(
            project=self.project, template='standard', title='任务一', request='一', work_mode='current_branch'
        ))
        k2 = self.engine.action('issue', dict(
            project=self.project, template='standard', title='任务二', request='二', work_mode='current_branch'
        ))
        i2 = self.db.get('issues', k2)

        # Simulate k1 actively running
        import threading
        self.engine.jobs[k1] = threading.Event()
        try:
            with self.assertRaisesRegex(ValueError, '当前分支任务'):
                self.engine.schedule(i2)
        finally:
            self.engine.jobs.pop(k1, None)

        # Detached HEAD blocks cleanly
        sha = git(self.repo, 'rev-parse', 'HEAD').stdout.strip()
        git(self.repo, 'checkout', '-q', sha)
        with patch('wans_app.engine.harness.run') as runner:
            self.engine.action('start', dict(id=k2))
            issue = self.wait_issue(k2, 'blocked')
            runner.assert_not_called()
        self.assertIn('游离 HEAD', issue['events'][-1]['text'])

    def test_current_branch_excluded_from_worktree_management(self):
        k_direct = self.engine.action('issue', dict(
            project=self.project, template='standard', title='直改', request='测试', work_mode='current_branch'
        ))
        i_direct = self.db.get('issues', k_direct)
        i_direct.update(path=str(self.repo), workspace='active', branch='main', base='main')
        self.db.save('issues', i_direct)

        # Orphan check ignores direct-branch paths and doesn't crash
        self.assertEqual(repo.orphaned(self.db.root, self.db.data['projects'], self.db.data['issues']), {})
        # Same filter as /api/workspaces uses
        managed = [i for i in self.db.view()['issues'] if i['workspace'] == 'active' and not repo.is_direct_branch(i)]
        self.assertFalse(any(i['id'] == k_direct for i in managed))


if __name__ == '__main__':
    unittest.main()
