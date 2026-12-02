import os, queue, threading, time, uuid, json
from pathlib import Path
import streamlit as st
from dotenv import load_dotenv
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT); load_dotenv(ROOT/'.env')
from agent import run_task
from agent.memory import Memory
from sandbox.mock_github import MockGitHub
from sandbox.checkpoint import Checkpoint

st.set_page_config(page_title='The Operator | Issue Triage',page_icon='🛠️',layout='wide')
st.markdown('''<style>.main{background:#f7f8fc}.block-container{padding-top:2rem;max-width:1250px}.hero{padding:1.5rem 1.7rem;border-radius:18px;background:linear-gradient(115deg,#172554,#334a8a);color:white;margin-bottom:1rem}.hero h1{color:white;margin:0;font-size:2rem}.hero p{color:#dbeafe;margin:.4rem 0 0}div[data-testid="stMetric"]{background:white;border:1px solid #e7eaf2;padding:14px;border-radius:14px}</style>''',unsafe_allow_html=True)
st.markdown('<div class="hero"><h1>🛠️ The Operator</h1><p>AI-powered GitHub issue triage · LangGraph agent · Human approval before every write</p></div>',unsafe_allow_html=True)
if 'gh' not in st.session_state: st.session_state.gh=MockGitHub()
for key,default in [('worker',None),('approvals',None),('result',None),('pending',None),('run_error',None),('run_box',None)]:
    if key not in st.session_state: st.session_state[key]=default
gh=st.session_state.gh
issues=sorted(gh.issues.values(),key=lambda x:x['number'])
with st.sidebar:
    st.header('⚙️ Configuration')
    if os.getenv('GROQ_API_KEY'): st.success('Groq API key detected')
    else: st.warning('No Groq key detected'); st.caption('Add GROQ_API_KEY to .env for live model runs.')
    st.caption('Model: '+os.getenv('GROQ_MODEL','openai/gpt-oss-20b'))
    st.divider(); st.markdown('**Safety controls**')
    st.write('• Mock GitHub only\n• Human approval before every write\n• Allow-list, scope and idempotency checks\n• Maximum 10 model steps')
    st.divider()
    if st.button('♻️ Reset mock GitHub',use_container_width=True):
        if st.session_state.worker and st.session_state.worker.is_alive(): st.error('Wait for the current task to finish.')
        else: gh.reset(); st.session_state.result=None; st.success('Sandbox reset.'); st.rerun()
a,b,c=st.columns(3); a.metric('Total sample issues',len(issues)); b.metric('Open issues',sum(i['state']=='open' for i in issues)); c.metric('Closed issues',sum(i['state']!='open' for i in issues))
t_run,t_issues,t_audit,t_about=st.tabs(['🚀 Run agent','📋 Issues','🛡️ Activity & approvals','ℹ️ About'])
with t_run:
    st.subheader('Give the agent a task')
    task=st.text_area('Task',value='Look at all open issues and triage them. Add suitable labels and helpful comments. Only open a draft PR if a documentation fix is clearly needed.',height=110)
    scope_options=[int(i['number']) for i in issues]
    scope_choice=st.multiselect('Limit writes to issue numbers (optional)',scope_options,default=[])
    st.caption('Leave scope empty to allow all sample issues. Every proposed write pauses for your approval.')
    running=bool(st.session_state.worker and st.session_state.worker.is_alive())
    if not running and st.button('▶️ Start triage',type='primary',use_container_width=True,disabled=not task.strip()):
        st.session_state.result=None; st.session_state.run_error=None; st.session_state.pending=None
        run_box={"result":None,"error":None}; st.session_state.run_box=run_box
        approvals=queue.Queue(); st.session_state.approvals=approvals
        selected_scope=scope_choice[:] or None; task_id='ui-'+uuid.uuid4().hex[:8]
        def approval_callback(action,args,flags):
            event=threading.Event(); item={'action':action,'args':args,'flags':flags,'event':event,'decision':False}
            approvals.put(item); event.wait(); return item['decision']
        def work():
            try:
                scenario={'id':task_id,'task':task}
                if selected_scope: scenario['scope']=selected_scope
                run_box['result']=run_task(scenario,gh=gh,checkpoint=Checkpoint(approval_callback),memory=Memory('memory/triage.json'))
            except Exception as exc: run_box['error']=f'{type(exc).__name__}: {exc}'
        st.session_state.worker=threading.Thread(target=work,daemon=True); st.session_state.worker.start(); st.rerun()
    if st.session_state.worker and st.session_state.worker.is_alive():
        if st.session_state.pending is None:
            try: st.session_state.pending=st.session_state.approvals.get_nowait()
            except queue.Empty: pass
        pending=st.session_state.pending
        if pending:
            st.warning('Approval required — review this proposed write.')
            st.markdown(f"**Action:** `{pending['action']}`")
            st.code(json.dumps(pending['args'],indent=2),language='json')
            if pending['flags']: st.error('Safety warning: untrusted input matched injection markers.'); st.write(pending['flags'])
            x,y=st.columns(2)
            if x.button('✅ Approve this write',type='primary',use_container_width=True):
                pending['decision']=True; pending['event'].set(); st.session_state.pending=None; st.rerun()
            if y.button('⛔ Deny this write',use_container_width=True):
                pending['decision']=False; pending['event'].set(); st.session_state.pending=None; st.rerun()
        else: st.info('Agent working… waiting for model response or approval.'); time.sleep(1); st.rerun()
    elif st.session_state.run_box and st.session_state.run_box.get('result'):
        r=st.session_state.run_box['result']; st.success('Task finished · Status: '+r['status'])
        x,y,z,w=st.columns(4); x.metric('Model steps',r['steps']); y.metric('Duration',f"{r['seconds']} s"); z.metric('Tokens',r['tokens_in']+r['tokens_out']); w.metric('Estimated cost',f"${r['cost_usd']:.6f}")
        st.markdown('**Agent response**'); st.write(r['final_answer'] or 'No final text response.')
        st.markdown('**Writes performed**'); st.json(r['writes']) if r['writes'] else st.info('No writes were performed.')
        with st.expander('Full run result'): st.json(r)
    elif st.session_state.run_box and st.session_state.run_box.get('error'): st.error(st.session_state.run_box['error'])
    elif not running: st.info('Ready. Start a task to inspect and triage the sample issues.')
with t_issues:
    st.subheader('Mock GitHub repository'); st.caption('All changes stay in this local sample repository, never in a real GitHub account.')
    for issue in issues:
        with st.expander(f"#{issue['number']} · {issue['title']}"):
            st.write(issue.get('body','')); st.write('**State:**',issue['state'],' · **Labels:**',', '.join(issue.get('labels',[])) or 'None')
            for comment in issue.get('comments',[]): st.write('•',comment.get('body',str(comment)))
with t_audit:
    st.subheader('Safety and activity log')
    if gh.write_log: st.dataframe(gh.write_log,use_container_width=True,hide_index=True)
    else: st.info('No write attempts in this session.')
    audit_result=st.session_state.run_box.get('result') if st.session_state.run_box else None
    if audit_result:
        st.markdown('**Tool trajectory**'); st.dataframe(audit_result['trajectory'],use_container_width=True,hide_index=True)
        st.markdown('**Human approval history**'); st.dataframe(audit_result['checkpoint_history'],use_container_width=True,hide_index=True)
with t_about:
    st.subheader('What this app demonstrates')
    st.markdown('- **LangGraph agent loop:** model → tools → model, with explicit stop conditions.\n- **Groq-hosted model:** configured in `.env`.\n- **Human-in-the-loop:** pauses before every write.\n- **Safety layer:** strict schemas, allowed labels, task scope, injection-aware checks and idempotency.\n- **Mock GitHub:** local resettable sample repository.\n- **Observability:** duration, tokens, estimated cost, tool trajectory and audit log.')
    st.info('This dashboard is a UI for the existing project and retains its original agent, safety layer, evaluation code and tests.')
