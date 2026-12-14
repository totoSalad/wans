import os
from pathlib import Path
import shutil
import subprocess
from . import skills


WORK_MODES = ('workspace', 'current_branch')
SNAPSHOT_MARKERS = ('chore(agent): baseline', 'chore(agent): uncommitted', 'uncommitted work from the local directory')


def is_direct_branch(issue):
    return issue.get('work_mode') == 'current_branch'


def current_branch(repo_path):
    p = git(repo_path, 'symbolic-ref', '--short', 'HEAD', check=False)
    branch = p.stdout.strip()
    if p.returncode or not branch:
        raise ValueError('当前仓库处于游离 HEAD 状态，请先切换到目标分支')
    return branch


def check_no_snapshot_commits(path, rev_range):
    subjects = git(path, 'log', '--format=%s', rev_range).stdout.lower()
    if any(marker in subjects for marker in SNAPSHOT_MARKERS):
        raise ValueError('任务历史包含自动快照提交，请修正后再交付')


def git(path, *args, check=True, timeout=45):
    cmd = ['git', '-c', 'core.quotepath=false', '-C', str(path), *args]
    p = subprocess.run(cmd, text=True, errors='replace', stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout, env={**os.environ, 'GIT_TERMINAL_PROMPT':'0'})
    if check and p.returncode:
        raise ValueError(p.stderr.strip() or 'Git 操作失败')
    return p


def validate_repo(repo, base):
    path = Path(repo).expanduser().resolve(strict=True)
    root = git(path, 'rev-parse', '--show-toplevel').stdout.strip()
    if Path(root).resolve() != path:
        raise ValueError('请输入 Git 仓库根目录')
    git(path, 'check-ref-format', '--branch', base)
    git(path, 'rev-parse', '--verify', 'refs/heads/' + base)
    return str(path)


def ensure_wans_exclude(repo_path):
    raw = git(repo_path, 'rev-parse', '--git-common-dir').stdout.strip()
    common_dir = Path(raw)
    if not common_dir.is_absolute():
        common_dir = (Path(repo_path) / common_dir).resolve()
    exclude = common_dir / 'info' / 'exclude'
    exclude.parent.mkdir(parents=True, exist_ok=True)
    text = exclude.read_text(encoding='utf-8') if exclude.exists() else ''
    entries = {line.strip() for line in text.splitlines()}
    if '.wans' not in entries and '.wans/' not in entries:
        prefix = '' if not text or text.endswith('\n') else '\n'
        exclude.write_text(text + prefix + '.wans/\n', encoding='utf-8')


def init_project_skills(repo_path):
    ensure_wans_exclude(repo_path)
    skills.sync_bundled(Path(repo_path) / '.wans' / 'skills', overwrite=True)


def ensure_workspace_skills(project_repo, worktree_path):
    ensure_wans_exclude(worktree_path)
    project_skills = Path(project_repo) / '.wans' / 'skills'
    if not project_skills.is_dir():
        init_project_skills(project_repo)
    worktree_skills = Path(worktree_path) / '.wans' / 'skills'
    if project_skills.is_dir() and project_skills.resolve() != worktree_skills.resolve():
        shutil.copytree(project_skills, worktree_skills, dirs_exist_ok=True)
    skills.sync_bundled(worktree_skills, overwrite=False)


def ensure_workspace(root, project, issue):
    if is_direct_branch(issue):
        path = Path(project['repo']).expanduser().resolve(strict=True)
        repo_root = git(path, 'rev-parse', '--show-toplevel').stdout.strip()
        if Path(repo_root).resolve() != path:
            raise ValueError('请输入 Git 仓库根目录')
        current_branch(path)
        ensure_workspace_skills(project['repo'], path)
        return str(path)
    path = root / 'worktrees' / issue['project'] / issue['id']
    if path.exists():
        if git(path, 'symbolic-ref','--short','HEAD').stdout.strip() != issue['branch']:
            raise ValueError('工作区分支与任务不匹配')
        ensure_workspace_skills(project['repo'], path)
        return str(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    git(project['repo'], 'worktree','add','-b',issue['branch'],str(path),'refs/heads/'+issue['base'])
    ensure_workspace_skills(project['repo'], path)
    return str(path)


def patches(path, args, untracked=False):
    cmd = ['diff','--no-ext-diff','--no-textconv','--no-renames']
    raw=git(path,*cmd,'--numstat','-z',*args,'--').stdout
    result=[]
    for row in raw.split('\0'):
        if not row: continue
        add,delete,name=row.split('\t',2)
        patch=git(path,*cmd,*args,'--',name).stdout
        status=git(path,*cmd,'--name-status',*args,'--',name).stdout[:1]
        result.append(dict(name=name,add=add,delete=delete,status=status,patch=patch))
    if untracked:
        for name in git(path,'ls-files','--others','--exclude-standard','-z').stdout.split('\0'):
            if not name: continue
            patch=git(path,*cmd,'--no-index','--','/dev/null',name,check=False).stdout
            result.append(dict(name=name,status='A',add=sum(x.startswith('+') and not x.startswith('+++') for x in patch.splitlines()),delete=0,patch=patch))
    return result


def demo_diff(issue):
    if issue['idx']<3: return dict(all=[],working=[],commits=[])
    name='src/workflow/approval.ts'
    patch='diff --git a/'+name+' b/'+name+'\n--- a/'+name+'\n+++ b/'+name+'\n@@ -8,3 +8,5 @@\n export function approve(node: Node) {\n-  return advance(node);\n+  const decision = recordDecision(node);\n+  persist(decision);\n+  return advance(node, decision);\n }'
    files=[dict(name=name,add=3,delete=1,patch=patch,status='M')]
    return dict(all=files,working=[],commits=[dict(hash='8c4a7d1',title='feat: '+issue['title'],files=files)])


def changes(issue, demo):
    if demo: return demo_diff(issue)
    if issue.get('archive'): return issue['archive']
    if not issue['path']: return dict(all=[],working=[],commits=[])
    p=issue['path']
    base=issue.get('base_sha') or git(p,'merge-base',issue['base'],'HEAD').stdout.strip()
    history=git(p,'log','--format=%H%x09%s',base+'..HEAD').stdout.splitlines()
    commits=[]
    for row in history:
        sha,title=row.split('\t',1)
        parent = sha+'^' if git(p,'rev-parse','-q','--verify',sha+'^',check=False).returncode==0 else '4b825dc642cb6eb9a060e54bf8d69288fbee4904'
        commits.append(dict(hash=sha,title=title,files=patches(p,[parent,sha])))
    return dict(all=patches(p,[base],True),working=patches(p,['HEAD'],True),commits=commits)


def is_branch_migrated(repo, branch, base='', base_sha=''):
    head_ref = 'refs/heads/' + branch
    candidates = []
    seen = set()

    def add_ref(ref):
        if ref and ref not in seen and git(repo, 'rev-parse', '-q', '--verify', ref, check=False).returncode == 0:
            seen.add(ref)
            candidates.append(ref)

    if base:
        add_ref('refs/heads/' + base)
    add_ref('refs/remotes/origin/' + branch)
    for ref in git(repo, 'for-each-ref', '--format=%(refname)', 'refs/heads', check=False).stdout.splitlines():
        if ref != head_ref:
            add_ref(ref)

    limit = [base_sha] if base_sha else []
    for ref in candidates:
        if git(repo, 'merge-base', '--is-ancestor', head_ref, ref, check=False).returncode == 0:
            return True
        cherry = git(repo, 'cherry', ref, head_ref, *limit, check=False)
        if cherry.returncode == 0:
            lines = [line for line in cherry.stdout.splitlines() if line.strip()]
            if lines and all(line.startswith('-') for line in lines):
                return True
    return False


def clean(project, issue, force=False):
    if is_direct_branch(issue): return
    p=issue['path']
    if not p: return
    repo=project['repo']
    branch=issue['branch']
    if git(p,'symbolic-ref','--short','HEAD').stdout.strip()!=branch:
        raise ValueError('工作区分支已改变，请人工检查')
    dirty=git(p,'status','--porcelain').stdout
    migrated=is_branch_migrated(repo,branch,issue.get('base',''),issue.get('base_sha',''))
    if (dirty or not migrated) and not force:
        raise ValueError('存在未提交或未合入的改动，清理需要再次确认')
    git(repo,'worktree','remove',*(['--force'] if force else []),p)
    git(repo,'branch','-D',branch)


def orphaned(root,projects,issues):
    """Only manage registered worktrees inside this daemon's own project roots."""
    known={str(Path(i['path']).resolve()) for i in issues if i.get('path') and not is_direct_branch(i)}
    result={}
    for project in projects:
        if project['demo']: continue
        folder=root/'worktrees'/project['id']
        if not folder.is_dir(): continue
        entries=git(project['repo'],'worktree','list','--porcelain','-z',check=False)
        for block in entries.stdout.split('\0\0'):
            fields=dict(line.split(' ',1) for line in block.split('\0') if ' ' in line)
            path=Path(fields.get('worktree','')).resolve()
            branch=fields.get('branch','').removeprefix('refs/heads/')
            if path.parent!=folder or str(path) in known or not path.is_dir() or not branch.startswith('wans/'): continue
            key='orphan:'+project['id']+':'+path.name
            result[key]=(project,dict(id=key,path=str(path),branch=branch,base=project['base']))
    return result
