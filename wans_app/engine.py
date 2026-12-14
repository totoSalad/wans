import base64
import hashlib
from contextlib import ExitStack
from copy import deepcopy
import json
import shlex
from pathlib import Path
import threading
import time
import uuid
from . import artifact_writer, artifacts, harness, reply, routing, repository as repo, skills as skill_lib
from .seed import now


def required(data,key):
    val=str(data.get(key,'')).strip()
    if not val: raise ValueError('请填写必填字段 '+key)
    return val


class Engine:
    def __init__(self,store):
        self.store=store
        self.jobs={}
        self.git_lock=threading.Lock()

    def event(self,i,kind,text,step=None,**meta):
        with self.store.lock:
            i['updated']=now()
            i['events'].append(dict(step=i['idx'] if step is None else step,kind=kind,text=text,at=i['updated'],**meta))
            self.store.save('issues',i)

    def template(self,d):
        name=required(d,'name')
        steps=deepcopy(d['steps'])
        for idx,s in enumerate(steps):
            s['title']=required(s,'title')
            if s['type'] not in ('agent','human_approval'): raise ValueError('节点类型无效')
            s.pop('strategy',None)
            for field in ('inputs','outputs'):
                s[field]=artifacts.file_names(s.get(field,[])) if s['type']=='agent' else []
            if s['type']=='agent':
                self.store.get('agents',s['agent'])
                seen=[]
                for a in s.get('collaborators',[]):
                    self.store.get('agents',a)
                    if a==s['agent']: raise ValueError('不能将主负责 Agent 设为协作者')
                    if a not in seen: seen.append(a)
                s['collaborators']=seen
                s['delegate_limit']=int(s.get('delegate_limit',2))
                if not 0<=s['delegate_limit']<=10: raise ValueError('最大委派轮数范围为 0–10')
                s['reject']=0
            else:
                s['collaborators']=[]
                s['delegate_limit']=0
                if idx and not 0<=int(s['reject'])<idx: raise ValueError('打回目标必须在当前步骤之前')
            s.pop('retries',None)
            if not 1<=int(s['timeout'])<=240: raise ValueError('节点超时范围为 1–240 分钟')
        budget=int(d['budget'])
        if not 1<=budget<=500: raise ValueError('消息上限范围为 1–500')
        return dict(id=d.get('id') or uuid.uuid4().hex[:10],name=name,steps=steps,budget=budget)

    def runnable(self,template):
        steps=template['steps']
        if not steps:
            raise ValueError('模板为空，请先添加步骤')

    def action(self,op,d):
        db=self.store
        with db.lock:
            if op=='project':
                name=required(d,'name')
                base=required(d,'base')
                path=repo.validate_repo(required(d,'repo'),base)
                if any(p['repo']==path for p in db.data['projects']): raise ValueError('这个仓库已接入')
                repo.init_project_skills(path)
                key=uuid.uuid4().hex[:8]
                prefix=''.join(c for c in name.upper() if c.isascii() and c.isalnum())[:8] or 'ISSUE'
                db.add('projects',dict(id=key,name=name,prefix=prefix,repo=path,base=base,demo=False,instructions=d.get('instructions','')))
                return key
            if op=='template':
                obj=self.template(d)
                db.save_definition('templates', obj, create=not d.get('id'))
                return obj['id']
            if op=='agent':
                name=required(d,'name')
                if d['harness'] not in harness.available() or d['permission'] not in ('workspace_write','read_only'): raise ValueError('角色配置无效')
                obj={k:str(d.get(k,'')) for k in ('name','harness','model','permission','skills','prompt')}
                if 'avatarData' in d:
                    encoded = d['avatarData']
                    if not isinstance(encoded, str) or len(encoded) > 180000:
                        raise ValueError('头像文件过大')
                    image = base64.b64decode(encoded, validate=True)
                    if image and (image[:16] != b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' or
                                  image[16:24] != (160).to_bytes(4,'big') * 2):
                        raise ValueError('头像格式无效，请重新选择图片')
                    obj['avatar_image'] = encoded
                    obj['avatar_version'] = hashlib.sha256(image).hexdigest()[:16] if image else ''
                obj['priced']=any(d.get(k) not in ('',None) for k in ('priceIn','priceCache','priceOut'))
                for k in ('priceIn','priceCache','priceOut'):
                    obj[k]=max(0,float(d.get(k) or 0))
                obj['id'] = d.get('id') or uuid.uuid4().hex[:8]
                if not d.get('id'):
                    obj['color'] = 'advisor'
                db.save_definition('agents', obj, create=not d.get('id'))
                return obj['id']
            if op=='issue':
                p=db.get('projects',d['project'])
                t=db.get('templates',d['template'])
                self.runnable(t)
                seq=max([int(i['id'].split('-')[-1]) for i in db.data['issues'] if i['id'].startswith(p['prefix']+'-')]+[0])+1
                key=p['prefix']+'-'+str(seq)
                if d.get('parent') and db.get('issues',d['parent'])['project']!=p['id']: raise ValueError('父任务必须属于同一项目')
                work_mode=str(d.get('work_mode') or 'workspace').strip()
                if work_mode not in repo.WORK_MODES: raise ValueError('无效的项目改动方式')
                direct=work_mode=='current_branch'
                base=p['base'] if p['demo'] or not direct else ''
                branch=(p['base'] if p['demo'] else '') if direct else 'wans/'+key.lower()
                obj=dict(id=key,project=p['id'],title=required(d,'title'),request=required(d,'request'),parent=d.get('parent',''),priority=d.get('priority','普通'),work_mode=work_mode,base=base,branch=branch,template=deepcopy(t),status='todo',idx=0,workspace='',path='',events=[],sessions={},turns=0,created=now(),updated=now())
                db.add('issues',obj)
                return key
            if op=='pause':
                db.data['paused']=not db.data['paused']
                if db.data['paused']:
                    for job in self.jobs.values(): job.set()
                db.settings()
                return
            if op=='limit':
                n=int(d['limit'])
                if not 1<=n<=16: raise ValueError('并发范围为 1–16')
                db.data['limit']=n; db.settings(); return
            if op=='close' and str(d['id']).startswith('orphan:'):
                orphan=repo.orphaned(db.root,db.data['projects'],db.data['issues']).get(d['id'])
                if not orphan: raise ValueError('孤儿工作区已改变，请刷新')
                p,workspace=orphan
                repo.clean(p,workspace,d.get('confirm')==d['id'])
                return
            i=db.get('issues',d['id'])
            p=db.get('projects',i['project'])
            if op in ('comment','answer'):
                step=d.get('step',i['idx'])
                if type(step) is not int or not 0<=step<len(i['template']['steps']):
                    raise ValueError('阶段编号无效')
            if op=='request':
                if i['status'] in ('done','cancelled'): raise ValueError('已归档的任务为只读')
                if d.get('expected_request') != i['request']:
                    raise ValueError('任务需求已被其他窗口修改，请重新打开编辑后保存')
                request=required(d,'request')
                if request!=i['request']:
                    previous=i['request']
                    i['request']=request
                    self.event(i,'request_edit','已更新任务需求',before=previous,after=request)
            elif op=='comment':
                if i['status'] in ('done','cancelled'): raise ValueError('已归档的任务为只读')
                msg=required(d,'text')
                if d.get('agent'):
                    db.get('agents',d['agent'])
                    if i['status'] not in ('blocked','waiting_approval'): raise ValueError('可在挂起时提问 Agent')
                    self.schedule(i,adhoc=(d['agent'],msg,step))
                self.event(i,'comment',msg,step=step,to_agent=d.get('agent',''))
            elif op=='continue':
                wait = i.get('awaiting_reply')
                if (not wait or d.get('turn') != wait or d.get('step') != i['idx'] or
                        i['status'] != 'blocked' or i['id'] in self.jobs or db.data['paused']):
                    raise ValueError('该轮已结束、调度已暂停或节点已变更')
                msg = required(d, 'text')
                self.event(i, 'comment', msg, reply_to=wait)
                self.schedule(i)
            elif op=='answer':
                q=i.get('pending_question')
                if not q or q['id']!=d.get('question') or q['step']!=step or step!=i['idx'] or i['status']!='blocked':
                    raise ValueError('该问题已处理或阶段已变更')
                msg=required(d,'text')
                if db.data['paused'] or i['id'] in self.jobs:
                    raise ValueError('请先恢复调度或等待本轮结束')
                del i['pending_question']
                self.event(i,'answer',msg,step=step,question=q['text'],question_id=q['id'])
                self.schedule(i)
            elif op=='start':
                if i.get('pending_question'): raise ValueError('请在当前阶段回答 Agent 的问题')
                if i['status'] not in ('todo','blocked'): raise ValueError('当前状态不能启动')
                if i['status']=='todo' and not i['turns']:
                    template=db.get('templates',i['template']['id'])
                    self.runnable(template)
                    i['template']=deepcopy(template)
                self.schedule(i)
            elif op=='retry':
                if i['status'] in ('done','cancelled'):
                    raise ValueError('已归档的任务为只读')
                key=required(d,'run')
                if key.startswith('old-') and key[4:].isdecimal():
                    index=int(key[4:])
                    source=i['events'][index] if index<len(i['events']) else None
                else:
                    index=next((n for n,e in enumerate(i['events']) if e.get('run_id')==key),None)
                    source=i['events'][index] if index is not None else None
                if not source or not source.get('agent'):
                    raise ValueError('找不到可重试的消息')
                step=source['step']
                context=deepcopy(source.get('request'))
                if context is None:
                    previous=i['events'][:index]
                    role=source.get('role','lead')
                    extra=''
                    readonly=False
                    if role=='collaborator':
                        delegation=next((e for e in reversed(previous) if e['kind']=='delegate' and e.get('to_agent')==source['agent'] and e['step']==step),None)
                        if not delegation: raise ValueError('原消息缺少委派任务，无法重试')
                        extra='本次委派任务：\n'+delegation['text']
                    else:
                        comment=next((e for e in reversed(previous) if e['kind']=='comment' and e['step']==step),{})
                        if comment.get('to_agent')==source['agent']:
                            extra=comment['text']
                            readonly=True
                    context=dict(extra=extra,role=role,readonly=readonly,allow_question=role=='lead' and not readonly,
                                 delegate_remaining=None,history_end=index)
                if 'task_request' not in context:
                    edit=next((e for e in i['events'][index:] if e['kind']=='request_edit'),None)
                    context['task_request']=edit['before'] if edit else i['request']
                self.schedule(i,retry=dict(agent=source['agent'],step=step,source=key,context=context))
            elif op=='stop':
                if i['id'] not in self.jobs: raise ValueError('当前没有运行中的进程')
                self.jobs[i['id']].set()
            elif op in ('approve','reject'):
                if i['status']!='waiting_approval' or d.get('step')!=i['idx']: raise ValueError('审批状态已更新，请刷新')
                if i['id'] in self.jobs or db.data['paused']: raise ValueError('请先恢复调度或等待当前执行结束')
                current=i['template']['steps'][i['idx']]
                target=i['idx']+1 if op=='approve' else int(current['reject'])
                if op=='reject': required(d,'text')
                self.event(i,'decision',('已通过审批' if op=='approve' else '已打回修改')+' '+d.get('text',''),target=target)
                if op=='reject': routing.rewind(i,target)
                else: i['idx']=target
                self.schedule(i)
            elif op=='close':
                if i['id'] in self.jobs: raise ValueError('请先暂停当前节点')
                if i['status'] in ('done','cancelled') and i['workspace']!='active': raise ValueError('任务已归档')
                direct=repo.is_direct_branch(i)
                if i['path']:
                    snap=repo.changes(i,False)
                    if not direct:
                        repo.clean(p,i,d.get('confirm')==i['id'])
                    i.update(archive=snap,path='')
                i.pop('pending_question',None)
                i.pop('awaiting_reply',None)
                i['workspace']='archived' if direct else 'cleaned'
                if i['status']!='done': i['status']='cancelled'
                self.event(i,'system','任务已关闭并归档（当前分支代码已保留）' if direct else '任务已关闭，工作区与临时分支已清理')
            else: raise ValueError('未知操作')

    def schedule(self,i,adhoc=None,retry=None):
        if self.store.data['paused'] or i['id'] in self.jobs: raise ValueError('调度已暂停或该任务正在执行')
        if repo.is_direct_branch(i):
            for running_id in self.jobs:
                other=self.store.get('issues',running_id)
                if other['project']==i['project'] and repo.is_direct_branch(other):
                    raise ValueError(f'同项目已有当前分支任务 {running_id} 正在执行，请等待其结束后重试')
        stop=threading.Event()
        self.jobs[i['id']]=stop
        if retry and retry['context']['allow_question']:
            routing.rewind(i,retry['step'])
            i.pop('pending_question',None)
            i.pop('output_cycle',None)
        if not adhoc:
            if not retry or retry['context']['allow_question']:
                i.pop('awaiting_reply', None)
                i['status']='running'
        self.store.save('issues',i)
        threading.Thread(target=self.worker,args=(i,stop,adhoc,retry),daemon=True).start()

    def _step_history(self, issue, step_index, history_end=None):
        with self.store.lock:
            names = {a['id']: a['name'] for a in self.store.data['agents']}
            entries = []
            for e in issue['events'][:history_end]:
                if e['kind'] == 'decision' and e.get('target') == step_index:
                    entries.clear()
                    continue
                if e.get('step') != step_index:
                    continue
                kind = e.get('kind')
                if kind == 'run_end' and e.get('role') in ('lead', 'collaborator') and e.get('text', '').strip():
                    agent_name = names.get(e.get('agent', ''), e.get('agent', ''))
                    label = f"{agent_name}（主节点）" if e['role'] == 'lead' else f"{agent_name}（协作）"
                    entries.append(f"[{label}]\n{e['text']}")
                elif kind == 'delegate' and e.get('text', '').strip():
                    from_name = names.get(e.get('from_agent', ''), e.get('from_agent', ''))
                    to_name = names.get(e.get('to_agent', ''), e.get('to_agent', ''))
                    label = f"{from_name} 委派给 {to_name}（第 {e.get('round', 1)} 轮）"
                    entries.append(f"[{label}]\n{e['text']}")
                elif kind == 'answer':
                    entries.append(f"[用户回答]\n问题：{e['question']}\n回答：{e['text']}")
                elif kind == 'comment' and not e.get('to_agent'):
                    entries.append(f"[用户]\n{e['text']}")
        return '\n\n'.join(entries)

    def turn(self,i,p,s,aid,stop,extra='',role='lead',readonly=False,step_index=None,allow_question=False,delegate_remaining=None,history_end=None,retry_of='',task_request=None):
        db=self.store
        documents=artifacts.inputs(db.root,i,s)
        with db.lock:
            if i['turns']>=i['template']['budget']: raise ValueError('已达到工作流消息上限')
            agent=deepcopy(db.get('agents',aid))
            if readonly: agent['permission']='read_only'
            i['turns']+=1
            if history_end is None:
                history_end=len(i['events'])
            if task_request is None:
                task_request=i['request']
            db.save('issues',i)
        step_index=i['idx'] if step_index is None else step_index
        started=time.monotonic()
        meta=dict(agent=aid,harness=agent['harness'],model=agent['model'],role=role,
                  step=step_index,run_id=uuid.uuid4().hex)
        def emit(kind,text,**details):
            self.event(i,kind,text,elapsed_ms=round((time.monotonic()-started)*1000),**meta,**details)

        emit('run_start','开始执行',retry_of=retry_of,
             request=dict(extra=extra,role=role,readonly=readonly,allow_question=allow_question,
                          delegate_remaining=delegate_remaining,history_end=history_end,task_request=task_request))
        try:
            result=self.run_agent(i,p,s,agent,stop,extra,role,readonly,documents,step_index,allow_question,emit,delegate_remaining=delegate_remaining,history_end=history_end,task_request=task_request)
        except Exception as err:
            emit('run_error',str(err))
            raise
        emit('run_end',result.text,system_response=result.control if not result.legacy else {})
        result.run_id = meta['run_id']
        return result

    def run_agent(self,i,p,s,agent,stop,extra,role,readonly,documents,step_index,allow_question,emit,delegate_remaining=None,history_end=None,task_request=None):
        outputs=s.get('outputs',[]) if role=='lead' and not readonly else []
        if p['demo']:
            if stop.wait(.45): raise ValueError('示例执行已暂停')
            if outputs:
                files = {name: '# '+i['title']+'\n\n'+task_request for name in outputs}
                with self.store.lock:
                    for name, body in files.items():
                        self.write_artifact(i, step_index, outputs, name, body, stop)
            out='已完成「'+s['title']+'」的示例处理。'
            emit('message',out,input=2450,cached=920,output=316,duration=4,cost=.003024,saved=.00069)
            return reply.Reply(out, {'jump': {'idx': step_index+1}} if allow_question and not readonly else {})
        direct=repo.is_direct_branch(i)
        current_branch=repo.current_branch(i['path'])
        if not direct and current_branch!=i['branch']:
            raise ValueError('任务工作区分支发生变化，请检查后重试')
        repo.ensure_workspace_skills(p['repo'], i['path'])
        feedback=next((e['text'] for e in reversed(i['events'][:history_end]) if e['kind']=='decision' and e.get('target')==step_index), '')
        skill_entries=skill_lib.resolve(i['path'], agent.get('skills',''), always_include=('wans',))
        skill_index=skill_lib.format_index(skill_entries)
        history = self._step_history(i, step_index, history_end)
        is_lead_control = bool(allow_question and role=='lead' and not readonly)
        if is_lead_control:
            identity = '主节点'
        elif role == 'collaborator':
            if agent['permission'] == 'read_only':
                identity = '协作 Agent（只读，受主节点委派协助处理本次任务，完成后直接用正文汇报）'
            else:
                identity = '协作 Agent（受主节点委派在当前任务工作区处理本次任务，可按需修改代码并验证，完成后直接用正文汇报）'
        elif readonly:
            identity = '临时咨询（只读，仅供当前对话参考）'
        else:
            identity = '节点执行'
        if agent['permission'] == 'read_only':
            discipline = ('当前为只读节点：优先使用本轮提供的材料，必要时用文件读取工具核对仓库，不得修改仓库文件'
                          + ('；终端仅用于执行本轮 Wans 产物写入命令。' if outputs else '。'))
        elif direct:
            discipline = '当前任务采用「直接在当前分支操作」模式，直接在项目主仓库工作（非独立 worktree）。严禁创建自动快照提交或使用 --force 强推；具体代码修改与 Git 操作边界以角色提示词和节点提示词为准。'
        else:
            discipline = '当前任务采用「独立工作区」模式，任务分支位于独立 worktree 中。严禁创建自动快照提交或使用 --force 强推；严禁在当前工作区内自行删除工作区或任务分支（关闭任务时由 Wans 清理）；具体代码修改与 Git 操作边界以角色提示词和节点提示词为准。'
        if is_lead_control:
            protocol_lines = [
                '返回格式：',
                '先用正常正文向用户说明结果、判断或待确认事项。默认不用带上 ---system response---（不带则停在当前节点等待用户回复）。',
                '仅当需要向 Wans 发送流程控制指令时，才在正文末尾追加由一对 ---system response--- 包裹的合法 JSON 对象（详细规范与示例见 wans 技能）：',
                '---system response---',
                '{"jump": {"idx": <目标整数>, "reason": "<简短依据>"}}',
                '---system response---',
            ]
            if step_index + 1 < len(i['template']['steps']):
                protocol_lines.append(routing.instructions(i['template']['steps'], step_index))
            else:
                protocol_lines.append(
                    f'当前为最后节点，完成并结束流程时在 ---system response--- 中返回 {{"jump": {{"idx": {step_index + 1}, "reason": "已完成最后节点"}}}}。'
                )
            collaborators = s.get('collaborators', [])
            limit = int(s.get('delegate_limit', 2))
            remaining = limit if delegate_remaining is None else delegate_remaining
            if collaborators and limit > 0:
                with self.store.lock:
                    agent_names = {a['id']: a['name'] for a in self.store.data['agents']}
                labels = [f"{cid}（{agent_names.get(cid, cid)}）" for cid in collaborators]
                if remaining > 0:
                    protocol_lines.append(
                        f'可委派协作 Agent：{"、".join(labels)}（本轮剩余可委派 {remaining}/{limit} 次）：'
                        '在 ---system response--- 中返回 {"delegate": "角色 ID", "task": "具体问题"}（角色 ID 须填英文 ID，不能与 jump 同轮使用）。'
                    )
                else:
                    protocol_lines.append(
                        f'本节点协作委派已达上限（{limit}/{limit} 次），本轮不能再发起 delegate；'
                        '请根据当前结果推进（jump）或直接用正文说明剩余问题等待人工介入。'
                    )
            return_protocol = '\n'.join(protocol_lines)
        else:
            return_protocol = '返回格式：直接用正常正文回复，不要附带 ---system response---。'
        base_sha_line = ['任务起始提交（base_sha）：' + i['base_sha']] if i.get('base_sha') else []
        repo_context=(['项目主仓库：'+p['repo'],'改动方式：直接在当前分支操作','当前分支：'+current_branch,*base_sha_line,'当前工作目录：'+i['path']]
                      if direct else ['项目主仓库：'+p['repo'],'改动方式：独立工作区（worktree）','项目基准分支：'+i['base'],'当前任务分支：'+current_branch,*base_sha_line,'当前工作区：'+i['path']])
        parts=[agent['prompt'],p['instructions'],s['prompt'] if role=='lead' else '',
               *repo_context,'任务需求：'+task_request,
               f"当前步骤：{s['title']}（idx={step_index}，从 0 开始）",
               '当前身份：'+identity,discipline,return_protocol]
        before=repo.changes(i,False) if agent['permission']=='read_only' else None
        head=repo.git(i['path'],'rev-parse','HEAD').stdout
        with ExitStack() as run:
            if outputs:
                def write(name, text):
                    with self.store.lock:
                        return self.write_artifact(i, step_index, outputs, name, text, stop)
                address = run.enter_context(artifact_writer.endpoint(write, outputs))
                agent['artifact_drafts'] = str(Path(address).parent/'drafts')
                cmd = shlex.join([*routing.command('artifact','write'), address])
                parts.extend([
                    '本轮须交付产物：'+json.dumps(outputs, ensure_ascii=False),
                    '本轮产物写入命令：'+cmd+' <文件名>',
                    '本轮草稿目录：'+agent['artifact_drafts']+'（写入步骤与 --draft 用法见 wans 技能，须在推进前完成全部产物写入）。',
                ])
            parts.extend([
                skill_index, *documents, feedback,
                ('本节点对话记录：\n'+history) if history else '',
                extra,
            ])
            if s.get('diff'):
                files=repo.patches(i['path'],[i['base_sha']],True)
                parts.append('当前代码 Diff（基线到工作区，含未跟踪文件）：\n'+
                             ('\n'.join(f['patch'] for f in files) or '无代码变更'))
            prompt='\n\n'.join(filter(None,parts))
            raw,_,usage=harness.run(agent,i['path'],prompt,None,s['timeout'],stop,emit)
            result=reply.parse(raw)
        if before is None:
            repo.check_no_snapshot_commits(i['path'], head.strip()+'..HEAD')
        if before is not None and (before!=repo.changes(i,False) or head!=repo.git(i['path'],'rev-parse','HEAD').stdout):
            raise ValueError('只读节点产生了仓库改动，请人工检查')
        cache=usage['cached']; rate=agent.get('priceIn',0)
        usage['priced']=agent.get('priced','priceIn' in agent)
        usage['cost']=((usage['input']-cache)*rate+cache*agent.get('priceCache',0)+usage['output']*agent.get('priceOut',0))/1e6
        usage['saved']=cache*(rate-agent.get('priceCache',0))/1e6
        emit('usage','本轮用量',**usage)
        return result

    def write_artifact(self, issue, idx, outputs, name, text, stop):
        if stop.is_set() or issue['idx'] != idx:
            raise ValueError('本轮写入已关闭')
        if not isinstance(name, str) or name not in outputs:
            raise ValueError('文件名必须属于本节点声明的输出')
        if not isinstance(text, str) or not text.strip():
            raise ValueError('交付文件必须包含非空 UTF-8 正文')
        entry = issue.get('artifacts', {}).get(name)
        cycle = issue['output_cycle']
        if entry and artifacts.content(self.store.root, issue, name) == text:
            entry.update(step=idx, cycle=cycle)
            self.store.save('issues', issue)
            return '内容一致：'+name
        action = '修改' if entry else '生成'
        artifacts.store_files(self.store.root, issue, {name: text}, idx, cycle)
        self.event(issue, 'artifact', '已'+action+'产物：'+name, name=name, operation=action)
        return '已'+action+'：'+name

    def worker(self,i,stop,adhoc,retry=None):
        db=self.store
        p=db.get('projects',i['project'])
        acquired=False
        try:
            with db.changed:
                while getattr(self,'active',0)>=db.data['limit'] and not stop.is_set(): db.changed.wait(.4)
                if stop.is_set(): raise ValueError('调度已暂停')
                self.active=getattr(self,'active',0)+1
                acquired=True
            if not p['demo'] and not i['path']:
                path=repo.ensure_workspace(db.root,p,i)
                head_sha=repo.git(path,'rev-parse','HEAD').stdout.strip()
                updates=dict(path=path,workspace='active',base_sha=head_sha)
                if repo.is_direct_branch(i):
                    branch=repo.current_branch(path)
                    updates.update(branch=branch,base=branch)
                with db.lock:
                    i.update(updates)
                    db.save('issues',i)
            elif p['demo']:
                with db.lock:
                    i['workspace']='active'
                    db.save('issues',i)
            steps=i['template']['steps']
            if adhoc:
                self.turn(i,p,{**steps[adhoc[2]],'outputs':[]},adhoc[0],stop,adhoc[1],readonly=True,step_index=adhoc[2])
                return
            if retry and not retry['context']['allow_question']:
                self.turn(i,p,steps[retry['step']],retry['agent'],stop,step_index=retry['step'],
                          retry_of=retry['source'],**retry['context'])
                return
            while i['idx']<len(steps):
                if stop.is_set(): raise ValueError('执行已暂停')
                s=steps[i['idx']]
                if s['type']=='human_approval':
                    with db.lock:
                        i['status']='waiting_approval'
                        self.event(i,'system','等待人工审批')
                    return
                with db.lock:
                    i.setdefault('output_cycle', uuid.uuid4().hex)
                collaborators=s.get('collaborators',[])
                delegate_limit=int(s.get('delegate_limit',2))
                delegations_used=0
                while True:
                    remaining=max(0, delegate_limit - delegations_used)
                    if retry:
                        result=self.turn(i,p,s,retry['agent'],stop,step_index=retry['step'],
                                         retry_of=retry['source'],**retry['context'])
                        retry=None
                    else:
                        result=self.turn(i,p,s,s['agent'],stop,allow_question=True,delegate_remaining=remaining)
                    signal=result.control
                    if 'jump' in signal and signal.get('delegate'):
                        raise ValueError('请完成委派后，在最终交付时指定跳转')
                    if 'delegate' not in signal or signal.get('delegate') in (None, ''):
                        break
                    if not collaborators:
                        raise ValueError('当前节点未配置可委派的协作 Agent')
                    if delegate_limit <= 0 or delegations_used >= delegate_limit:
                        raise ValueError(f'已达到本节点最大委派轮数上限（{delegate_limit} 轮）')
                    aid=signal.get('delegate')
                    if not isinstance(aid, str) or aid not in collaborators:
                        raise ValueError('无效的委派目标：'+str(aid)+'，可选角色 ID：'+', '.join(collaborators))
                    task=signal.get('task')
                    if not isinstance(task, str) or not task.strip():
                        raise ValueError('委派指令缺少有效的 task 说明')
                    with db.lock:
                        cycle=i['output_cycle']
                        cycle_round=sum(1 for d in i.get('delegations', []) if d.get('step') == i['idx'] and d.get('cycle') == cycle) + 1
                        record=dict(id=uuid.uuid4().hex[:12], step=i['idx'], cycle=cycle, round=cycle_round,
                                    from_agent=s['agent'], to_agent=aid, task=task,
                                    from_run_id=result.run_id, to_run_id='', reply='',
                                    status='running', at=now(), completed_at='')
                        i.setdefault('delegations', []).append(record)
                        db.save('issues', i)
                    self.event(i,'delegate',task,step=i['idx'],cycle=cycle,round=cycle_round,
                               from_agent=s['agent'],to_agent=aid,delegation_id=record['id'])
                    try:
                        answer=self.turn(i,p,s,aid,stop,'本次委派任务：\n'+task,role='collaborator',readonly=False)
                    except Exception as err:
                        with db.lock:
                            record['status']='error'
                            record['error']=str(err)
                            record['completed_at']=now()
                            db.save('issues', i)
                        raise
                    with db.lock:
                        record['to_run_id']=answer.run_id
                        record['reply']=answer.text
                        record['status']='completed'
                        record['completed_at']=now()
                        db.save('issues', i)
                    delegations_used += 1
                    if stop.is_set(): raise ValueError('执行已暂停')
                if stop.is_set(): raise ValueError('执行已暂停')
                with db.lock:
                    jump=None
                    if 'jump' in signal:
                        if signal.get('delegate'):
                            raise ValueError('跳转与本轮委派冲突')
                        jump=routing.destination(steps,i['idx'],signal['jump'])
                    if result.legacy and 'artifacts' in signal:
                        artifacts.save_outputs(db.root, i, s, result.text)
                        for name in s.get('outputs', []):
                            i['artifacts'][name]['cycle'] = i['output_cycle']
                    if jump is None:
                        i.update(status='blocked', awaiting_reply=result.run_id)
                        self.event(i,'system','当前节点等待继续')
                        return
                    if jump is not None:
                        missing = [name for name in s.get('outputs', []) if
                                   i.get('artifacts', {}).get(name, {}).get('cycle') != i['output_cycle']]
                        if missing:
                            raise ValueError('节点尚未交付文件：'+'、'.join(missing))
                    self.event(i,'handoff',result.text[-4000:])
                with db.lock:
                    i.pop('output_cycle', None)
                    routing.advance(i,*jump,now())
                    db.save('issues',i)
            with db.lock:
                i['idx']=len(steps)-1
                i['status']='done'
                if repo.is_direct_branch(i) and not p['demo'] and i.get('path'):
                    snap=repo.changes(i,False)
                    i.update(archive=snap,path='',workspace='archived')
                elif p['demo']:
                    i['workspace']='archived' if repo.is_direct_branch(i) else 'cleaned'
                self.event(i,'system','工作流已完成')
        except Exception as err:
            with db.lock:
                if not adhoc and not (retry and not retry['context']['allow_question']): i['status']='blocked'
                self.event(i,'error',str(err),step=adhoc[2] if adhoc else retry['step'] if retry else i['idx'])
        finally:
            with db.changed:
                if acquired: self.active-=1
                self.jobs.pop(i['id'],None)
                db.rev+=1
                db.changed.notify_all()
