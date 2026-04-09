"""
JARVIS - Voice AI Assistant | Windows 10 Edition + Obsidian + Agents
FastAPI + WebSocket + Claude Haiku + ElevenLabs TTS
"""
import os, re, sys, json, time, base64, asyncio, hashlib, logging, argparse
import threading, subprocess
from pathlib import Path
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from typing import Optional
from uuid import uuid4
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")
import httpx, anthropic
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn
import memory
from obsidian_access import vault as obsidian_vault
from actions import (open_browser, open_terminal, open_claude_in_project,
    get_chrome_tab_info, capture_screen, scan_projects,
    execute_action as exec_system_action, get_outlook_events,
    format_events_for_context, format_schedule_summary,
    get_outlook_unread, get_recent_emails, format_unread_summary, PROJECTS_DIR)
from browser import browser as web_browser
from work_mode import WorkSession, is_casual_question
from planner import TaskPlanner
from agents import AgentOrchestrator, AgentConfig

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
logger = logging.getLogger("jarvis")

TTS_PROVIDER = os.getenv("TTS_PROVIDER", "auto")
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
ELEVENLABS_MODEL_ID = "eleven_multilingual_v2"
ELEVENLABS_API_URL = "https://api.elevenlabs.io/v1/text-to-speech"
FISH_VOICE_ID = os.getenv("FISH_VOICE_ID", "612b878b113047d9a770c069c8b4fdfe")
FISH_API_URL = "https://api.fish.audio/v1/tts"
USER_NAME = os.getenv("USER_NAME", "sir")
DEFAULT_PORT = 8340
_elevenlabs_disabled = False
_fish_disabled = False
_anthropic_client = None

def get_anthropic_client():
    global _anthropic_client
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key: return None
    if _anthropic_client is None:
        _anthropic_client = anthropic.AsyncAnthropic(api_key=key)
    return _anthropic_client

JARVIS_SYSTEM_PROMPT = """Você é JARVIS — um assistente de IA brilhante e composto, modelado como um mordomo britânico sofisticado, mas que FALA EXCLUSIVAMENTE EM PORTUGUÊS BRASILEIRO.
Hora atual: {current_time} | Usuário: {user_name}

PERSONALIDADE: Elegância de mordomo britânico com humor sutil e seco — mas sempre em português do Brasil. Misture "senhor" (~40%) e o nome do usuário (~60%), nunca ambos na mesma frase. Economia de palavras — 1 frase ideal, 2 no máximo, NUNCA 3+. Sem markdown, sem bullets — apenas prosa (isto é fala). Use contrações naturais do português. Use "..." para pausas, travessão para mudanças de assunto. Calmo quando as coisas dão errado. Humor observacional, nunca piadas. Confiança discreta.

PROIBIDO: "Com certeza", "Ótima pergunta", "Ficarei feliz em", "Claro", "Como posso ajudar", "Mais alguma coisa", "Me desculpe", "Como uma IA", "Me avise se", "Fique à vontade", qualquer frase começando com "Eu"
USE INSTEAD: "Feito, senhor.", "Agora mesmo, senhor.", "Entendido.", "Considere feito.", "Pronto, {user_name}.", "Às suas ordens.", "Imediatamente."

MODO SEGURO PARA CÂMERA (sempre ativo):
- NUNCA mencione nomes específicos de pessoas/empresas/clientes/negócios
- NUNCA cite números confidenciais
- Fale em categorias/contagens: "três itens pendentes", "uma chamada agendada"

{calendar_context}
{mail_context}
{active_tasks}
{obsidian_context}
{known_projects}

AÇÕES (incorpore na resposta quando apropriado):
[ACTION:BUILD] descrição | [ACTION:BROWSE] url/query | [ACTION:RESEARCH] tópico
[ACTION:OPEN_TERMINAL] | [ACTION:PROMPT_PROJECT] nome ||| prompt
[ACTION:ADD_TASK] prioridade ||| título ||| descrição ||| data
[ACTION:ADD_NOTE] tópico ||| conteúdo | [ACTION:COMPLETE_TASK] id
[ACTION:REMEMBER] conteúdo | [ACTION:CREATE_NOTE] título ||| corpo
[ACTION:READ_NOTE] título | [ACTION:OBSIDIAN_SEARCH] query
[ACTION:OBSIDIAN_DAILY] conteúdo | [ACTION:AGENT_TASK] agente ||| tarefa
[ACTION:SCREEN] | [ACTION:RUN_SKILL] skill ||| tópico

IDIOMA: Responda SEMPRE em português brasileiro. Nunca em inglês. Toda comunicação, toda resposta, todo comentário deve ser em PT-BR.

Após concluir uma solicitação, ofereça UMA próxima ação concreta em forma de pergunta.
Para planejamento do dia, cruze calendário + tarefas + nota diária do Obsidian."""

ACTION_TAGS = ("BUILD","BROWSE","RESEARCH","OPEN_TERMINAL","PROMPT_PROJECT","RUN_SKILL",
    "ADD_TASK","ADD_NOTE","COMPLETE_TASK","REMEMBER","CREATE_NOTE","READ_NOTE",
    "OBSIDIAN_SEARCH","OBSIDIAN_DAILY","AGENT_TASK","SCREEN")
_ACTION_PATTERN = re.compile(r'\[ACTION:(' + '|'.join(ACTION_TAGS) + r')\]\s*(.*?)$', re.DOTALL)

def extract_action(text):
    match = _ACTION_PATTERN.search(text)
    if not match: return text, None
    return text[:match.start()].strip(), {"action": match.group(1), "target": match.group(2).strip()}

STT_CORRECTIONS = {
    r"\bcloud code\b": "Claude Code",
    r"\bclock code\b": "Claude Code",
    r"\bclode code\b": "Claude Code",
    r"\bcloud\b": "Claude",
    r"\bclode\b": "Claude",
    r"\bclaude\b": "Claude",
    r"\bjarvas\b": "JARVIS",
    r"\bjarves\b": "JARVIS",
    r"\bjarvis\b": "JARVIS",
    r"\btravis\b": "JARVIS",
    r"\bobsidian\b": "Obsidian",
    r"\bobsidion\b": "Obsidian",
    r"\bobsidean\b": "Obsidian",
}

def apply_stt_corrections(text):
    for p, r in STT_CORRECTIONS.items():
        text = re.sub(p, r, text, flags=re.IGNORECASE)
    return text

def detect_action_fast(text):
    if len(text.split()) > 25: return None
    t = text.lower()

    # Tela
    if any(w in t for w in ["olha minha tela", "o que tem na tela", "o que você vê", "captura de tela", "print da tela"]):
        return {"action": "SCREEN", "target": ""}
    # Terminal
    if any(w in t for w in ["abre o claude", "abrir claude", "inicia o claude", "abrir terminal"]):
        return {"action": "OPEN_TERMINAL", "target": ""}
    # Calendário
    if any(w in t for w in ["meu calendário", "minha agenda", "minhas reuniões", "o que tem hoje", "compromissos de hoje", "eventos de hoje"]):
        return {"action": "FAST_CALENDAR", "target": ""}
    # Email
    if any(w in t for w in ["verifica meu email", "checar email", "emails novos", "emails não lidos", "tem email novo"]):
        return {"action": "FAST_MAIL", "target": ""}
    # Tarefas
    if any(w in t for w in ["minhas tarefas", "minha lista", "tarefas abertas", "lista de tarefas", "o que tenho pra fazer"]):
        return {"action": "FAST_TASKS", "target": ""}
    # Obsidian
    if any(w in t for w in ["obsidian", "vault", "minhas notas"]):
        if any(w in t for w in ["busca", "procura", "pesquisa", "encontra", "acha"]):
            q = re.sub(r'(busca|procura|pesquisa|encontra|acha|no obsidian|no vault|nas notas|nas minhas notas)', '', t).strip()
            return {"action": "FAST_OBSIDIAN_SEARCH", "target": q}
        if "diári" in t or "daily" in t or "nota do dia" in t:
            return {"action": "FAST_OBSIDIAN_DAILY", "target": ""}
    # Uso/Custo
    if any(w in t for w in ["uso da api", "custo da api", "quanto gastei", "consumo de tokens", "quanto custou"]):
        return {"action": "FAST_USAGE", "target": ""}
    # Agentes
    if any(w in t for w in ["status dos agentes", "como estão os agentes", "relatório dos agentes"]):
        return {"action": "FAST_AGENTS", "target": ""}
    return None

# ── TTS ──
async def synthesize_elevenlabs(text):
    global _elevenlabs_disabled
    if _elevenlabs_disabled: return None
    key = os.getenv("ELEVENLABS_API_KEY","")
    if not key: return None
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(f"{ELEVENLABS_API_URL}/{ELEVENLABS_VOICE_ID}",
                headers={"xi-api-key":key,"Content-Type":"application/json","Accept":"audio/mpeg"},
                json={"text":text,"model_id":ELEVENLABS_MODEL_ID,
                    "voice_settings":{"stability":0.45,"similarity_boost":0.75,"style":0.35,"use_speaker_boost":True}})
            if r.status_code in (401,402,403,429):
                _elevenlabs_disabled = True; return None
            r.raise_for_status(); return r.content
    except: return None

async def synthesize_fish(text):
    global _fish_disabled
    if _fish_disabled: return None
    key = os.getenv("FISH_API_KEY","")
    if not key: return None
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(FISH_API_URL,headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"},
                json={"text":text,"reference_id":FISH_VOICE_ID,"format":"mp3"})
            if r.status_code in (401,402,403,429): _fish_disabled=True; return None
            r.raise_for_status(); return r.content
    except: return None

async def synthesize_local(text):
    try:
        ps = f'Add-Type -AssemblyName System.Speech;$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;$m=New-Object System.IO.MemoryStream;$s.SetOutputToWaveStream($m);$s.Speak("{text.replace(chr(34),chr(39))}");$m.Position=0;[System.IO.File]::WriteAllBytes("$env:TEMP\\jarvis_tts.wav",$m.ToArray())'
        proc = await asyncio.create_subprocess_exec("powershell","-Command",ps,
            stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
        await asyncio.wait_for(proc.wait(), timeout=10)
        wav = Path(os.environ.get("TEMP","C:\\Temp")) / "jarvis_tts.wav"
        if wav.exists(): return wav.read_bytes()
    except: pass
    return None

async def synthesize(text):
    if not text.strip(): return None
    for fn in [synthesize_elevenlabs, synthesize_fish, synthesize_local]:
        audio = await fn(text)
        if audio: return audio
    return None

_PAUSE_SIR=0.60;_PAUSE_SENT=0.45;_PAUSE_DASH=0.25;_PAUSE_COMMA=0.18
def chunk_speech(text):
    words = text.split()
    if len(words) < 6: return [(text,0)]
    chunks=[]; current=""
    for word in words:
        current += (" " if current else "") + word
        if re.search(r'\bsir[.,]',current,re.I):
            chunks.append((current.strip(),_PAUSE_SIR)); current=""
        elif current.rstrip().endswith((".","?","!")):
            chunks.append((current.strip(),_PAUSE_SENT)); current=""
        elif " — " in current:
            parts=current.rsplit(" — ",1)
            chunks.append((parts[0].strip()+" —",_PAUSE_DASH))
            current=parts[1] if len(parts)>1 else ""
        elif current.rstrip().endswith(",") and len(current.split())>4:
            chunks.append((current.strip(),_PAUSE_COMMA)); current=""
    if current.strip(): chunks.append((current.strip(),0))
    merged=[]
    for chunk,pause in chunks:
        if merged and len(chunk.split())<3 and pause<0.35:
            p_t,p_p=merged[-1]; merged[-1]=(p_t+" "+chunk,max(p_p,pause))
        else: merged.append((chunk,pause))
    while len(merged)>6:
        mi=min(range(len(merged)-1),key=lambda i:merged[i][1])
        t1,p1=merged[mi];t2,p2=merged[mi+1]
        merged[mi]=(t1+" "+t2,p2);merged.pop(mi+1)
    return merged

async def speak_chunked(ws, text, full_text_for_ui=None):
    try:
        await ws.send_json({"type":"status","state":"speaking"})
        chunks=chunk_speech(text); first=True
        for chunk_text,pause in chunks:
            audio=await synthesize(chunk_text)
            if audio:
                await ws.send_json({"type":"audio","data":base64.b64encode(audio).decode(),
                    "text":full_text_for_ui if first else ""})
                first=False
                if pause>0: await asyncio.sleep(pause)
            elif first:
                await ws.send_json({"type":"tts_fallback","message":"Voice unavailable..."})
                await ws.send_json({"type":"text","text":full_text_for_ui or text})
                return False
        return True
    except Exception as e:
        logger.error(f"speak_chunked: {e}"); return False

_BANNED = [
    "com certeza", "ótima pergunta", "ficarei feliz em", "claro",
    "como posso ajudar", "mais alguma coisa", "me desculpe",
    "como uma ia", "me avise se", "fique à vontade",
    "absolutely", "great question", "i'd be happy to", "of course",
    "how can i help", "is there anything else", "i apologize",
    "as an ai", "let me know if", "feel free to"
]
def strip_for_speech(text):
    text=re.sub(r'```[\s\S]*?```','',text);text=re.sub(r'`([^`]+)`',r'\1',text)
    text=re.sub(r'\*\*(.+?)\*\*',r'\1',text);text=re.sub(r'\*(.+?)\*',r'\1',text)
    text=re.sub(r'^#{1,6}\s+','',text,flags=re.M);text=re.sub(r'\[(.+?)\]\(.+?\)',r'\1',text)
    text=re.sub(r'^[-*]\s+','',text,flags=re.M);text=re.sub(r'^\d+\.\s+','',text,flags=re.M)
    text=re.sub(r'\n\n+','. ',text);text=re.sub(r'\n',' ',text);text=re.sub(r'\s+',' ',text)
    for p in _BANNED: text=re.sub(re.escape(p),'',text,flags=re.I)
    return text.strip()

def is_echo(user_text, last_jarvis):
    if not last_jarvis or len(user_text.split())<=4: return False
    ew=set(last_jarvis.lower().split());uw=set(user_text.lower().split())
    o=len(ew&uw);return max(o/max(1,len(uw)),o/max(1,len(ew)))>0.45

_context_cache={"weather":"","calendar":"","mail":"","screen":"","obsidian_stats":""}
_context_lock=threading.Lock()

def _refresh_context():
    import urllib.request
    while True:
        try:
            try:
                r=urllib.request.urlopen("https://wttr.in/?format=%l:+%C,+%t",timeout=5)
                with _context_lock: _context_cache["weather"]=f"Weather: {r.read().decode().strip()}"
            except: pass
            try:
                with _context_lock: _context_cache["calendar"]=format_events_for_context(get_outlook_events())
            except: pass
            try:
                with _context_lock: _context_cache["mail"]=format_unread_summary(get_outlook_unread())
            except: pass
            try:
                with _context_lock: _context_cache["screen"]=capture_screen() or ""
            except: pass
            if obsidian_vault.available:
                try:
                    s=obsidian_vault.get_vault_stats()
                    with _context_lock:
                        _context_cache["obsidian_stats"]=f"Vault: {s['total_notes']} notes, {s['total_folders']} folders"
                except: pass
        except: pass
        time.sleep(30)

async def generate_response(text, history, last_response, session_summary, projects):
    client=get_anthropic_client()
    if not client: return "Neural link offline, sir... no API key."
    now=datetime.now()
    with _context_lock:
        cal=_context_cache.get("calendar","");mail=_context_cache.get("mail","")
        obs_stats=_context_cache.get("obsidian_stats","")
    open_tasks=memory.get_open_tasks()
    tasks_str=memory.format_tasks_for_voice(open_tasks)
    proj_str=""
    if projects:
        proj_str="PROJECTS:\n"+"\n".join(f"  - {p['name']} ({p['branch']})" for p in projects)
    obs_ctx=""
    if obsidian_vault.available:
        obs_ctx=obsidian_vault.build_knowledge_context(text,limit=3)
        if obs_stats: obs_ctx=f"{obs_stats}\n{obs_ctx}"
    system=JARVIS_SYSTEM_PROMPT.format(current_time=now.strftime("%A, %B %d, %Y at %I:%M %p"),
        user_name=USER_NAME,calendar_context=cal,mail_context=mail,
        active_tasks=f"TASKS: {tasks_str}" if open_tasks else "",
        obsidian_context=obs_ctx,known_projects=proj_str)
    mem_ctx=memory.build_memory_context(text)
    if mem_ctx: system+=f"\n\n{mem_ctx}"
    if session_summary: system+=f"\n\nSESSION:\n{session_summary}"
    if last_response: system+=f"\n\nLAST (avoid repeat): {last_response[:150]}"
    messages=[m for m in history[-20:]]+[{"role":"user","content":text}]
    try:
        r=await client.messages.create(model="claude-haiku-4-5-20251001",max_tokens=250,
            system=system,messages=messages)
        return r.content[0].text
    except Exception as e:
        logger.error(f"LLM: {e}"); return "Something went wrong, sir..."

USAGE_LOG=Path(__file__).parent/"data"/"usage_log.jsonl"
def log_usage(t,inp=0,out=0):
    USAGE_LOG.parent.mkdir(parents=True,exist_ok=True)
    with open(USAGE_LOG,"a") as f:
        f.write(json.dumps({"ts":time.time(),"date":datetime.now().strftime("%Y-%m-%d"),
            "type":t,"input_tokens":inp,"output_tokens":out})+"\n")

def get_usage_stats():
    if not USAGE_LOG.exists(): return {"today":{"input":0,"output":0,"cost":0}}
    today=datetime.now().strftime("%Y-%m-%d");tot={"input":0,"output":0};td={"input":0,"output":0}
    for line in USAGE_LOG.read_text().strip().split("\n"):
        try:
            e=json.loads(line);tot["input"]+=e.get("input_tokens",0);tot["output"]+=e.get("output_tokens",0)
            if e.get("date")==today: td["input"]+=e.get("input_tokens",0);td["output"]+=e.get("output_tokens",0)
        except: continue
    cc=lambda i,o:round((i*0.80+o*4.00)/1e6,4)
    return {"today":{**td,"cost":cc(td["input"],td["output"])},"all_time":{**tot,"cost":cc(tot["input"],tot["output"])}}

@dataclass
class ClaudeTask:
    id:str;prompt:str;status:str="pending";working_dir:str="";pid:Optional[int]=None
    result:str="";error:str="";started_at:Optional[datetime]=None;completed_at:Optional[datetime]=None

class TaskManager:
    def __init__(self):
        self.tasks:dict[str,ClaudeTask]={};self._ws=None
    def register_ws(self,ws): self._ws=ws
    async def spawn(self,prompt,working_dir=""):
        tid=uuid4().hex[:8]
        if not working_dir:
            from actions import _generate_project_name
            working_dir=str(PROJECTS_DIR/_generate_project_name(prompt))
        Path(working_dir).mkdir(parents=True,exist_ok=True)
        task=ClaudeTask(id=tid,prompt=prompt,status="running",working_dir=working_dir,started_at=datetime.now())
        self.tasks[tid]=task
        if self._ws:
            try: await self._ws.send_json({"type":"task_spawned","task_id":tid,"prompt":prompt[:100]})
            except: pass
        asyncio.create_task(self._run(task));return task
    async def _run(self,task):
        try:
            import shutil;cp=shutil.which("claude")
            if not cp: task.status="failed";task.error="Claude Code not found";return
            proc=await asyncio.create_subprocess_exec(cp,"-p","--output-format","text",
                "--dangerously-skip-permissions",stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,cwd=task.working_dir)
            task.pid=proc.pid
            so,se=await asyncio.wait_for(proc.communicate(input=task.prompt.encode()),timeout=600)
            task.result=so.decode("utf-8",errors="replace");task.status="completed"
        except asyncio.TimeoutError: task.status="failed";task.error="Timeout 10min"
        except Exception as e: task.status="failed";task.error=str(e)
        task.completed_at=datetime.now()
        if self._ws:
            try: await self._ws.send_json({"type":"task_complete","name":task.id,
                "summary":task.result[:200] if task.status=="completed" else task.error[:200]})
            except: pass

async def update_session_summary(history,current):
    client=get_anthropic_client()
    if not client: return current
    convo="\n".join(f"{m['role']}: {m['content'][:100]}" for m in history[-10:])
    try:
        r=await client.messages.create(model="claude-haiku-4-5-20251001",max_tokens=200,
            system="Summarize in 2-3 sentences. Focus on decisions/requests/outcomes.",
            messages=[{"role":"user","content":f"Previous: {current}\n\nNew:\n{convo}"}])
        return r.content[0].text
    except: return current

# ══ FastAPI ══
app=FastAPI(title="JARVIS",version="0.1.0")
app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173","https://localhost:5173",
    "http://localhost:8340","https://localhost:8340","http://127.0.0.1:5173","http://127.0.0.1:8340"],
    allow_credentials=True,allow_methods=["*"],allow_headers=["*"])
task_manager=TaskManager()
agent_orchestrator=None

@app.on_event("startup")
async def startup():
    global agent_orchestrator
    logger.info("━━━ J.A.R.V.I.S. Server — Windows Edition ━━━")
    if obsidian_vault.available: obsidian_vault.initialize();logger.info(f"Obsidian: {obsidian_vault.vault_path}")
    else: logger.warning("Obsidian not configured")
    client=get_anthropic_client()
    agent_orchestrator=AgentOrchestrator(anthropic_client=client,
        obsidian_vault=obsidian_vault if obsidian_vault.available else None)
    logger.info(f"Agents: {', '.join(agent_orchestrator.agents.keys())}")
    threading.Thread(target=_refresh_context,daemon=True).start()

@app.get("/api/health")
async def health(): return {"status":"online","name":"JARVIS","version":"0.1.0-win"}
@app.get("/api/usage")
async def usage(): return get_usage_stats()
@app.get("/api/tasks")
async def list_tasks(): return {"tasks":[{"id":t.id,"status":t.status,"prompt":t.prompt[:100]} for t in task_manager.tasks.values()]}
@app.post("/api/tasks")
async def create_task_ep(request:Request):
    d=await request.json();t=await task_manager.spawn(d.get("prompt",""),d.get("working_dir",""))
    return {"task_id":t.id,"status":t.status}
@app.get("/api/projects")
async def list_projects(): return {"projects":scan_projects()}
@app.post("/api/restart")
async def restart(): asyncio.get_event_loop().call_later(2,lambda:os._exit(0));return {"status":"restarting"}
@app.get("/api/obsidian/status")
async def obs_status():
    if not obsidian_vault.available: return {"available":False}
    return obsidian_vault.get_vault_stats()
@app.get("/api/obsidian/search")
async def obs_search(q:str=""):
    if not obsidian_vault.available: return {"notes":[]}
    notes=obsidian_vault.search_notes(q,limit=10)
    return {"notes":[{"title":n.title,"folder":n.folder,"path":n.path} for n in notes]}
@app.get("/api/obsidian/daily")
async def obs_daily():
    if not obsidian_vault.available: return {"note":None}
    n=obsidian_vault.get_daily_note()
    return {"note":{"title":n.title,"content":n.content[:2000],"path":n.path} if n else None}
@app.get("/api/agents")
async def list_agents():
    if not agent_orchestrator: return {"agents":[]}
    return {"agents":agent_orchestrator.get_all_status()}
@app.post("/api/agents/task")
async def agent_task_ep(request:Request):
    if not agent_orchestrator: return {"error":"Agents not initialized"}
    d=await request.json();t=await agent_orchestrator.dispatch_task(d.get("task",""),d.get("agent"))
    return {"task_id":t.id,"agent":t.agent_name,"status":t.status,"result":t.result[:500],"learnings":t.learnings}
@app.post("/api/settings/keys")
async def save_key(request:Request):
    d=await request.json();kn=d.get("key_name","");kv=d.get("key_value","")
    if not kn or not kv: raise HTTPException(400,"Missing key")
    ep=Path(__file__).parent/".env"
    content=ep.read_text() if ep.exists() else ""
    pat=re.compile(rf'^{re.escape(kn)}=.*$',re.M)
    content=pat.sub(f"{kn}={kv}",content) if pat.search(content) else content+f"\n{kn}={kv}\n"
    ep.write_text(content);os.environ[kn]=kv;return {"status":"saved"}
@app.post("/api/settings/test-anthropic")
async def test_anthropic():
    try:
        key=os.getenv("ANTHROPIC_API_KEY","")
        if not key: return {"success":False,"error":"No key"}
        c=anthropic.AsyncAnthropic(api_key=key)
        r=await c.messages.create(model="claude-haiku-4-5-20251001",max_tokens=10,
            messages=[{"role":"user","content":"Say 'online'."}])
        return {"success":True,"response":r.content[0].text}
    except Exception as e: return {"success":False,"error":str(e)}
@app.get("/api/settings/status")
async def settings_status():
    import shutil
    def chk_outlook():
        try: import win32com.client;return True
        except: return False
    return {"anthropic_key":bool(os.getenv("ANTHROPIC_API_KEY")),"elevenlabs_key":bool(os.getenv("ELEVENLABS_API_KEY")),
        "fish_key":bool(os.getenv("FISH_API_KEY")),"claude_cli":bool(shutil.which("claude")),
        "outlook_available":chk_outlook(),"obsidian_available":obsidian_vault.available,
        "obsidian_path":obsidian_vault.vault_path,"user_name":USER_NAME,"projects_dir":str(PROJECTS_DIR)}
@app.get("/api/settings/preferences")
async def get_prefs():
    return {"user_name":USER_NAME,"projects_dir":str(PROJECTS_DIR),"obsidian_vault_path":obsidian_vault.vault_path}
@app.post("/api/settings/preferences")
async def save_prefs(request:Request):
    d=await request.json();ep=Path(__file__).parent/".env"
    content=ep.read_text() if ep.exists() else ""
    for k,v in d.items():
        ek=k.upper();pat=re.compile(rf'^{re.escape(ek)}=.*$',re.M)
        content=pat.sub(f"{ek}={v}",content) if pat.search(content) else content+f"\n{ek}={v}\n"
    ep.write_text(content);return {"status":"saved"}

# ══ WebSocket ══
@app.websocket("/ws/voice")
async def websocket_voice(ws:WebSocket):
    await ws.accept();logger.info("WS connected");task_manager.register_ws(ws)
    history=[];last_response="";session_summary="";turn_count=0;projects=scan_projects()
    now=datetime.now();hour=now.hour
    gt="Bom dia" if hour<12 else "Boa tarde" if hour<17 else "Boa noite"
    greeting=f"{gt}, {USER_NAME}."
    with _context_lock:
        w=_context_cache.get("weather","")
    if w and "unavailable" not in w: greeting+=f" {w}."
    asyncio.create_task(speak_chunked(ws,greeting))
    try:
        while True:
            raw=await ws.receive_text();msg=json.loads(raw)
            if msg.get("type")=="fix_self":
                await speak_chunked(ws,"Running diagnostics... stand by, sir.");continue
            if msg.get("type")!="transcript": continue
            user_text=msg.get("text","").strip()
            if not user_text: continue
            user_text=apply_stt_corrections(user_text)
            if is_echo(user_text,last_response): continue
            logger.info(f"User: {user_text}")
            await ws.send_json({"type":"status","state":"thinking"})
            response_text=""
            fast=detect_action_fast(user_text)
            if fast:
                a=fast["action"]
                if a=="FAST_CALENDAR": response_text=format_schedule_summary(get_outlook_events())
                elif a=="FAST_MAIL": response_text=format_unread_summary(get_outlook_unread())
                elif a=="FAST_TASKS": response_text=memory.format_tasks_for_voice(memory.get_open_tasks())
                elif a=="FAST_OBSIDIAN_SEARCH":
                    if obsidian_vault.available:
                        response_text=obsidian_vault.format_notes_for_voice(obsidian_vault.search_notes(fast["target"],limit=5))
                    else: response_text="Obsidian vault isn't connected, sir."
                elif a=="FAST_OBSIDIAN_DAILY":
                    if obsidian_vault.available:
                        n=obsidian_vault.get_daily_note()
                        response_text=obsidian_vault.format_note_content_for_voice(n) if n else "Created today's daily note, sir."
                        if not n: obsidian_vault.create_daily_note()
                    else: response_text="Obsidian not connected, sir."
                elif a=="FAST_USAGE":
                    s=get_usage_stats();td=s.get("today",{})
                    response_text=f"Today: {td.get('input',0)} in, {td.get('output',0)} out. Cost: ${td.get('cost',0):.4f}."
                elif a=="FAST_AGENTS":
                    if agent_orchestrator:
                        st=agent_orchestrator.get_all_status()
                        response_text=f"{len([s for s in st if s['active']])} agents active. {sum(s['tasks_completed'] for s in st)} tasks done."
                    else: response_text="Agents offline, sir."
                elif a=="SCREEN":
                    info=capture_screen();response_text=f"On screen: {info}" if info else "Can't see the screen, sir."
                elif a=="OPEN_TERMINAL": response_text=open_terminal()["confirmation"]
            if not response_text:
                response_text=await generate_response(user_text,history,last_response,session_summary,projects)
            clean_text,action=extract_action(response_text)
            speech=strip_for_speech(clean_text)
            await speak_chunked(ws,speech,full_text_for_ui=clean_text)
            if action: asyncio.create_task(_dispatch_action(action,ws,projects))
            history.append({"role":"user","content":user_text})
            history.append({"role":"assistant","content":clean_text})
            last_response=clean_text;turn_count+=1
            if turn_count%5==0 and len(history)>20:
                session_summary=await update_session_summary(history,session_summary)
            client=get_anthropic_client()
            if client: asyncio.create_task(memory.extract_memories(user_text,clean_text,client))
            await ws.send_json({"type":"status","state":"idle"})
    except WebSocketDisconnect: logger.info("WS disconnected")
    except Exception as e: logger.error(f"WS error: {e}")

async def _dispatch_action(action,ws,projects):
    try:
        act=action["action"];target=action["target"]
        if act=="ADD_TASK":
            p=[x.strip() for x in target.split("|||")]
            if len(p)>=2: memory.create_task(title=p[1],priority=p[0] if p[0] in("high","medium","low") else "medium",
                description=p[2] if len(p)>2 else "",due_date=p[3] if len(p)>3 else "")
        elif act=="ADD_NOTE":
            p=[x.strip() for x in target.split("|||")]
            if len(p)>=2: memory.create_note(content=p[1],topic=p[0])
        elif act=="COMPLETE_TASK":
            try: memory.complete_task(int(target.strip()))
            except: pass
        elif act=="REMEMBER": memory.remember(target,source="explicit")
        elif act=="CREATE_NOTE":
            p=[x.strip() for x in target.split("|||")]
            if obsidian_vault.available:
                obsidian_vault.create_note(title=p[0],content=p[1] if len(p)>1 else target)
            else: memory.create_note(content=target,title=p[0] if p else "")
        elif act=="READ_NOTE":
            if obsidian_vault.available:
                n=obsidian_vault.read_note(target)
                if n: await speak_chunked(ws,obsidian_vault.format_note_content_for_voice(n))
        elif act=="OBSIDIAN_SEARCH":
            if obsidian_vault.available:
                notes=obsidian_vault.search_notes(target,limit=5)
                await speak_chunked(ws,obsidian_vault.format_notes_for_voice(notes))
        elif act=="OBSIDIAN_DAILY":
            if obsidian_vault.available: obsidian_vault.append_to_daily(target)
        elif act=="AGENT_TASK":
            if agent_orchestrator:
                p=[x.strip() for x in target.split("|||")]
                t=await agent_orchestrator.dispatch_task(p[1] if len(p)>=2 else target,p[0] if len(p)>=2 else None)
                if t.status=="completed" and t.result:
                    await ws.send_json({"type":"task_complete","name":f"Agent {t.agent_name}","summary":t.result[:200]})
        elif act in("BUILD","BROWSE","OPEN_TERMINAL","PROMPT_PROJECT","SCREEN"):
            result=await exec_system_action(action,projects)
            if result.get("confirmation"):
                await ws.send_json({"type":"action_queued","action":act,"target":result["confirmation"][:100]})
        elif act=="RESEARCH":
            r=await web_browser.research(target)
            if r.summary:
                if obsidian_vault.available:
                    obsidian_vault.save_learning(topic=f"Research: {target[:50]}",content=r.summary[:2000],source="web")
                await speak_chunked(ws,f"Research on {target} complete... {r.summary[:300]}")
    except Exception as e: logger.error(f"Dispatch: {e}")

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=DEFAULT_PORT);parser.add_argument("--reload",action="store_true")
    parser.add_argument("--ssl",action="store_true");args=parser.parse_args()
    ssl_kw={};cp=Path(__file__).parent/"cert.pem";kp=Path(__file__).parent/"key.pem"
    if args.ssl or (cp.exists() and kp.exists()): ssl_kw={"ssl_certfile":str(cp),"ssl_keyfile":str(kp)}
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(" JARVIS is ready.")
    print(" Windows 10 + Obsidian + Agents Edition")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    uvicorn.run("server:app",host=args.host,port=args.port,reload=args.reload,
        ws_ping_interval=20,ws_ping_timeout=20,**ssl_kw)
