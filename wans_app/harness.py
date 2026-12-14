import json
import os
import queue
import shutil
import signal
import subprocess
import threading
import time
import tempfile
from contextlib import ExitStack
from pathlib import Path


def executable(harness):
    name={'antigravity':'agy','codex':'codex','dsh':'dsh'}[harness]
    local=Path.home()/'.local'/'bin'/name
    return shutil.which(name) or (str(local) if local.is_file() and os.access(local,os.X_OK) else None)


def available():
    return {name:bool(executable(name)) for name in ('codex','antigravity','dsh')}


def stop_process(process):
    try: os.killpg(process.pid,signal.SIGTERM)
    except ProcessLookupError: pass


def run(agent, path, prompt, session, timeout, cancelled, emit):
    with ExitStack() as files:
        return _run(files,agent,path,prompt,session,timeout,cancelled,emit)


def _ag_tool_input(info, tool_name):
    """Format Antigravity tool parameters into a concise display string."""
    params = info.get('parameters')
    if isinstance(params, dict) and params.get('CommandLine'):
        text = str(params['CommandLine'])
    elif isinstance(params, dict) and params.get('Path'):
        text = str(params['Path'])
    elif params:
        text = json.dumps(params, ensure_ascii=False)
    else:
        text = tool_name
    return text[:6000]


def _ag_tool_detail(info):
    """Format Antigravity tool completion output or error."""
    err = info.get('error')
    if err:
        err_msg = str(err.get('message') if isinstance(err, dict) else err)
        return f'[ERROR] {err_msg}'[:6000], err_msg[:1000]
    out = info.get('output')
    if out not in (None, ''):
        detail = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        return detail[:6000], ''
    return '', ''


def _run(files,agent,path,prompt,session,timeout,cancelled,emit):
    harness=agent['harness']
    model=agent['model']
    readonly=agent['permission']=='read_only'
    if harness=='codex':
        cmd=['codex','exec','--json','--sandbox','read-only' if readonly else 'workspace-write']
        if model: cmd+=['--model',model]
        if session: cmd+=['resume',session]
        cmd+=['-']
    elif harness=='antigravity':
        cmd=['agy','--output-format','stream-json','--sandbox','--dangerously-skip-permissions','--mode','plan' if readonly else 'accept-edits']
        if model: cmd+=['--model',model]
        if agent.get('artifact_drafts'): cmd+=['--add-dir',agent['artifact_drafts']]
        if session: cmd+=['--conversation',session]
        cmd+=['--print',prompt]
    else:
        cmd=['dsh','--profile','headless']
        patches=[
            {'id':'credentials','disabled':False},
            {'id':'authorization','disabled':False},
            {'id':'deepseek-account','disabled':False},
        ]
        if model:
            provider, model_name = model.split('/', 1) if '/' in model else ('deepseek-official', model)
            patches.append({'id':'agent-default-model','config':{'provider':provider,'model':model_name}})
        patch=files.enter_context(tempfile.NamedTemporaryFile(mode='w',suffix='.yml'))
        json.dump(patches,patch)
        patch.flush()
        cmd+=['--patch',patch.name]
        cmd+=['--json','--permission-mode','read-only' if readonly else 'workspace-write','--approval-policy','never']
        if session: cmd+=['--session-id',session]
        cmd+=['-']
    binary=executable(harness)
    if not binary: raise ValueError('本机未找到 '+cmd[0])
    cmd[0]=binary
    process=subprocess.Popen(cmd,cwd=path,start_new_session=True,text=True,errors='replace',
                             stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    lines=queue.Queue()
    def reader():
        try:
            if harness in ('codex','dsh'): process.stdin.write(prompt)
            process.stdin.close()
            for line in process.stdout: lines.put(line)
        finally: lines.put(None)
    threading.Thread(target=reader,daemon=True).start()
    started=time.monotonic()
    last=''
    output=''
    usage={}
    ag_active_tools=set()
    ag_step_texts={}
    ag_last_tool_error=''
    try:
        while True:
            if cancelled.is_set(): raise ValueError('执行已暂停，可重试当前节点')
            if time.monotonic()-started>timeout*60: raise ValueError('节点执行超时')
            try: line=lines.get(timeout=.2)
            except queue.Empty: continue
            if line is None: break
            last=line.strip()[:4000] or last
            try: e=json.loads(line)
            except ValueError: continue
            kind=e.get('type')
            session=e.get('thread_id') or e.get('session_id') or session
            if harness=='antigravity':
                ev=e.get('event')
                if ev=='init':
                    session=e.get('conversation_id') or session
                elif ev=='step_update':
                    su=e.get('step_update') or {}
                    session=su.get('conversation_id') or session
                    step_type=su.get('step_type')
                    state=su.get('state')
                    step_idx=su.get('step_index')
                    if step_type=='tool':
                        info=su.get('tool_info') or {}
                        tool_name=str(su.get('tool_name') or info.get('name') or '工具')
                        call_id=f'step-{step_idx}' if step_idx is not None else ''
                        input_text=_ag_tool_input(info,tool_name)
                        if state=='ACTIVE':
                            if not call_id or call_id not in ag_active_tools:
                                if call_id: ag_active_tools.add(call_id)
                                emit('tool_start',input_text,call_id=call_id,tool_name=tool_name)
                        elif state in ('DONE','ERROR'):
                            detail,err_msg=_ag_tool_detail(info)
                            if err_msg: ag_last_tool_error=err_msg
                            if not call_id or call_id not in ag_active_tools:
                                detail=f'{input_text}\n{detail}'.strip()[:6000] if input_text else detail
                            ag_active_tools.discard(call_id)
                            emit('tool',detail,call_id=call_id,tool_name=tool_name)
                    elif step_type=='agent_response':
                        if su.get('text_delta'):
                            ag_step_texts[step_idx]=ag_step_texts.get(step_idx,'')+str(su['text_delta'])
                        if state=='DONE':
                            step_text=ag_step_texts.pop(step_idx,'')
                            if step_text.strip():
                                output=step_text
                                emit('message',step_text)
                elif ev=='result':
                    result=e.get('result')
                    if not isinstance(result,dict):
                        raise ValueError('Antigravity 最终事件缺少结果对象')
                    if result.get('status')!='SUCCESS':
                        raise ValueError(str(result.get('error') or result.get('status') or 'Antigravity 执行失败')[:4000])
                    response=result.get('response')
                    if not isinstance(response,str) or not response.strip():
                        denied=result.get('denied_actions')
                        if denied:
                            names=', '.join(str(d.get('display_name') or d.get('action') or d) for d in denied if d)
                            msg=f'Antigravity 权限被拒（{names}），未生成回复正文'
                            if ag_last_tool_error: msg+=f'：{ag_last_tool_error}'
                            raise ValueError(msg[:4000])
                        if ag_last_tool_error:
                            raise ValueError(f'Antigravity 最终事件缺少回复正文（最近工具错误：{ag_last_tool_error}）'[:4000])
                        raise ValueError('Antigravity 最终事件缺少回复正文')
                    if response!=output: emit('message',response)
                    output=response
                    session=result.get('conversation_id') or session
                    usage=dict(result.get('usage') or {})
                    usage['cached_input_tokens']=usage.get('cache_read_tokens',0)
                continue
            if harness=='dsh':
                session=e.get('sessionId') or session
                if kind=='text':
                    output=e.get('text','')
                    emit('message',output)
                elif kind=='final':
                    final=e.get('text','')
                    if final!=output: emit('message',final)
                    output=final
                elif kind in ('tool_call','tool_result'):
                    name=e.get('tool','')
                    payload=e.get('input',{}) if kind=='tool_call' else e.get('result','')
                    emit('tool_start' if kind=='tool_call' else 'tool',str(payload)[:6000],
                         call_id=str(e.get('callId','')),tool_name=name)
                elif kind=='status' and e.get('phase')=='step_end':
                    u=e.get('usage',{})
                    for src,dest in [('inputTokens','input_tokens'),('cacheReadTokens','cached_input_tokens'),('outputTokens','output_tokens')]:
                        usage[dest]=usage.get(dest,0)+u.get(src,0)
                continue
            item=e.get('item') or {}
            if kind=='item.started' and item.get('type') not in ('agent_message','reasoning'):
                emit('tool_start',str(item.get('command') or item.get('name') or item.get('type','')),
                     call_id=str(item.get('id','')),tool_name=item.get('type','工具'))
            elif kind=='item.completed':
                if item.get('type')=='agent_message':
                    output=item.get('text','')
                    emit('message',output)
                elif item.get('type')!='reasoning':
                    emit('tool',str(item.get('command') or item.get('name') or item.get('type'))+'\n'+str(item.get('aggregated_output',''))[-6000:],call_id=str(item.get('id','')),tool_name=item.get('type','工具'))
            elif kind=='assistant':
                for block in e.get('message',{}).get('content',[]):
                    if block.get('type')=='text':
                        output=block.get('text','')
                        emit('message',output)
                    elif block.get('type')=='tool_use':
                        emit('tool_start',str(block.get('input',{}))[:6000],call_id=str(block.get('id','')),tool_name=block.get('name','工具'))
            elif kind=='user':
                content=e.get('message',{}).get('content',[])
                for block in content if isinstance(content,list) else []:
                    if isinstance(block,dict) and block.get('type')=='tool_result':
                        emit('tool',str(block.get('content',''))[:6000],call_id=str(block.get('tool_use_id','')))
            elif kind=='stream_event':
                delta=(e.get('event') or {}).get('delta',{}).get('text')
                if delta: emit('delta',delta)
            elif kind=='result' and e.get('result'):
                if e.get('is_error'): raise ValueError(str(e['result'])[:4000])
                if not output: output=str(e['result']); emit('message',output)
            if kind=='error': last=str(e.get('message') or last)
            u=e.get('usage') or {}
            if u: usage=u
        if process.wait()!=0: raise ValueError(last or 'Harness 异常退出')
        if not output: raise ValueError('未收到可交接的 Agent 输出，请检查 Harness 事件格式')
        return output,session,dict(input=usage.get('input_tokens',0)+usage.get('cache_read_input_tokens',0),
                                   cached=usage.get('cached_input_tokens',usage.get('cache_read_input_tokens',0)),
                                   output=usage.get('output_tokens',0),duration=round(time.monotonic()-started))
    finally:
        if process.poll() is None:
            stop_process(process)
            try: process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL)
                process.wait()
