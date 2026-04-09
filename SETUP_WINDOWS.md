# JARVIS — Guia de Instalação Windows 10

## Pré-requisitos

- **Windows 10** (build 1903+)
- **Python 3.11+** — python.org/downloads
- **Node.js 18+** — nodejs.org
- **Google Chrome** — para Web Speech API
- **Git** — git-scm.com (opcional mas recomendado)

## Passo 1 — Chaves de API

### Anthropic (o cérebro)
1. Acesse console.anthropic.com
2. Crie conta ou faça login
3. Sidebar → API Keys → Create Key
4. Copie (começa com `sk-ant-...`)

### ElevenLabs (a voz)
1. Acesse elevenlabs.io
2. Crie conta gratuita
3. Ícone do perfil → API Keys → copie

### Custos estimados
- Anthropic (Haiku): ~$0.10-0.50/dia com uso moderado ($3-15/mês)
- ElevenLabs: Free (10k chars/mês) ou Starter $5/mês
- **Total: ~$5-20/mês**

## Passo 2 — Instalar JARVIS

Abra o **PowerShell** ou **Prompt de Comando** como Administrador:

```powershell
# Criar pasta do projeto
mkdir C:\Users\%USERNAME%\Desktop\jarvis
cd C:\Users\%USERNAME%\Desktop\jarvis

# Copie todos os arquivos do projeto para esta pasta
# (server.py, memory.py, obsidian_access.py, actions.py, etc.)

# Criar ambiente virtual Python
python -m venv .venv
.venv\Scripts\activate

# Instalar dependências Python
pip install -r requirements.txt

# Instalar Playwright browsers
playwright install chromium

# Instalar dependências do frontend
cd frontend
npm install
cd ..

# Gerar certificados SSL
openssl req -x509 -newkey rsa:2048 -keyout key.pem -out cert.pem -days 365 -nodes -subj "/CN=localhost"
```

> Se `openssl` não estiver disponível, instale via Git (vem junto)
> ou baixe Win32 OpenSSL de slproweb.com

## Passo 3 — Configurar

```powershell
# Copiar arquivo de exemplo
copy .env.example .env

# Editar com suas chaves
notepad .env
```

Preencha no `.env`:
```
ANTHROPIC_API_KEY=sk-ant-seu-key-aqui
ELEVENLABS_API_KEY=seu-key-aqui
USER_NAME=Arthur
OBSIDIAN_VAULT_PATH=C:\Users\SeuUser\Documents\MeuVault
PROJECTS_DIR=C:\Users\SeuUser\Desktop
```

## Passo 4 — Configurar Obsidian

1. Se ainda não tem, baixe Obsidian em obsidian.md
2. Crie ou abra seu vault
3. Coloque o caminho completo no `.env` em `OBSIDIAN_VAULT_PATH`
4. O JARVIS criará automaticamente as pastas:
   - `JARVIS/Agents/` — perfis dos agentes
   - `JARVIS/Memory/Facts/` — fatos aprendidos
   - `JARVIS/Memory/Conversations/` — histórico
   - `JARVIS/Memory/Learning/` — aprendizados dos agentes
   - `Daily Notes/` — notas diárias

## Passo 5 — Iniciar

### Terminal 1 — Backend:
```powershell
cd C:\Users\%USERNAME%\Desktop\jarvis
.venv\Scripts\activate
python server.py
```
Você verá: `JARVIS is ready.`

### Terminal 2 — Frontend:
```powershell
cd C:\Users\%USERNAME%\Desktop\jarvis\frontend
npm run dev
```

### Abrir no Chrome:
```
http://localhost:5173
```

1. Clique na página (Chrome precisa disso para habilitar áudio)
2. Diga "Good morning, JARVIS"
3. Ouça a resposta

## Troubleshooting

| Problema | Solução |
|----------|---------|
| Sem som | Clique na página primeiro. Chrome bloqueia áudio. |
| JARVIS ouve a si mesmo | Use fones de ouvido |
| Speech not supported | Use Google Chrome, não Edge/Firefox |
| Não conecta | Verifique os dois terminais rodando |
| Outlook erro | Instale pywin32: `pip install pywin32` |
| Obsidian não conecta | Verifique caminho no .env (use \\ ou /) |
| openssl não encontrado | Instale Git for Windows (inclui openssl) |

## Coisas para testar

### Voz básica
- "Good morning, JARVIS"
- "What time is it?"
- "Plan my day"

### Tarefas
- "Add a task: review the marketing report, high priority"
- "What are my open tasks?"
- "Complete task 1"

### Obsidian
- "Search my vault for marketing"
- "Create a note called Project Ideas with some brainstorming"
- "What's in my daily note?"
- "Add to today's daily note: finished the client meeting"

### Agentes
- "Agent status"
- "Ask the researcher to analyze AI trends in e-commerce"
- "Have the writer draft a product description for Carpo Comfort"

### Memória
- "Remember that I prefer dark mode"
- "Remember my favorite stack is Next.js"

### Web
- "Search for the best restaurants near me"
- "Research the latest Facebook CAPI changes"

### Projetos
- "Build me a landing page for a coffee shop"
- "Open Claude Code"
