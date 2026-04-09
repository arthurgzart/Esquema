# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  JARVIS — Obsidian Vault Setup Script
#  Roda uma vez para criar toda a estrutura
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

param(
    [string]$VaultPath = ""
)

# Detectar vault path
if (-not $VaultPath) {
    # Tentar ler do .env
    $envFile = Join-Path $PSScriptRoot ".env"
    if (Test-Path $envFile) {
        $envContent = Get-Content $envFile
        foreach ($line in $envContent) {
            if ($line -match "^OBSIDIAN_VAULT_PATH=(.+)$") {
                $VaultPath = $Matches[1].Trim()
            }
        }
    }
}

if (-not $VaultPath) {
    Write-Host ""
    Write-Host "  JARVIS Obsidian Setup" -ForegroundColor Cyan
    Write-Host "  ━━━━━━━━━━━━━━━━━━━━" -ForegroundColor DarkCyan
    Write-Host ""
    $VaultPath = Read-Host "  Caminho do vault Obsidian (ex: D:\Docs\MeuVault)"
}

if (-not $VaultPath) {
    Write-Host "  Caminho vazio. Abortando." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "  Configurando vault em: $VaultPath" -ForegroundColor Yellow
Write-Host ""

# ── Criar pastas ──
$folders = @(
    "Daily Notes",
    "JARVIS",
    "JARVIS\Agents",
    "JARVIS\Agents\Logs",
    "JARVIS\Memory",
    "JARVIS\Memory\Facts",
    "JARVIS\Memory\Conversations",
    "JARVIS\Memory\Learning",
    "Templates",
    "Projects",
    "Projects\Carpo Comfort",
    "Projects\NeroSense",
    "Projects\_Template Projeto",
    "Marketing",
    "Marketing\Ads",
    "Marketing\Copy",
    "Marketing\Analises",
    "Tech",
    "Tech\GTM",
    "Tech\Facebook CAPI",
    "Tech\Stape",
    "SOPs",
    "Inbox",
    "Archive"
)

foreach ($f in $folders) {
    $path = Join-Path $VaultPath $f
    if (-not (Test-Path $path)) {
        New-Item -ItemType Directory -Path $path -Force | Out-Null
        Write-Host "  [+] $f" -ForegroundColor Green
    } else {
        Write-Host "  [=] $f (ja existe)" -ForegroundColor DarkGray
    }
}

# ── Criar Templates ──
Write-Host ""
Write-Host "  Criando templates..." -ForegroundColor Yellow

# Daily Note template
$dailyTemplate = @"
# {{date:YYYY-MM-DD}} - {{date:dddd}}

## Morning Briefing
_JARVIS briefing pendente..._

## Foco do Dia
1. 
2. 
3. 

## Tasks
- [ ] 
- [ ] 
- [ ] 

## Progresso dos Projetos
### Carpo Comfort
- Status: 
- Proximo passo: 

### NeroSense
- Status: 
- Proximo passo: 

## Insights do Dia


## Notas


## Agent Activity
_Resumo das atividades dos agentes hoje..._

## End of Day Review
- O que funcionou: 
- O que melhorar: 
- Prioridade para amanha: 
"@

$dailyPath = Join-Path $VaultPath "Templates\Daily Note.md"
if (-not (Test-Path $dailyPath)) {
    Set-Content -Path $dailyPath -Value $dailyTemplate -Encoding UTF8
    Write-Host "  [+] Templates/Daily Note.md" -ForegroundColor Green
}

# Projeto template
$projetoTemplate = @"
# {{title}}

## Overview
- **Status**: Em andamento
- **Inicio**: {{date:YYYY-MM-DD}}
- **Deadline**: 
- **Responsavel**: Arthur

## Objetivo


## Stack / Infraestrutura
- Plataforma: 
- Dominios: 
- Tracking: 

## Tarefas
- [ ] 
- [ ] 

## Metricas
| Metrica | Meta | Atual |
|---------|------|-------|
| | | |

## Decisoes Tomadas
- 

## Links Uteis
- 

## Historico
- Projeto criado
"@

$projPath = Join-Path $VaultPath "Templates\Projeto.md"
if (-not (Test-Path $projPath)) {
    Set-Content -Path $projPath -Value $projetoTemplate -Encoding UTF8
    Write-Host "  [+] Templates/Projeto.md" -ForegroundColor Green
}

# SOP template
$sopTemplate = @"
# SOP: {{title}}

**Ultima atualizacao**: {{date:YYYY-MM-DD}}
**Responsavel**: Arthur

## Objetivo


## Pre-requisitos
- 

## Passo a Passo

### 1. 


### 2. 


### 3. 


## Checklist Final
- [ ] 
- [ ] 

## Troubleshooting
| Problema | Solucao |
|----------|---------|
| | |
"@

$sopPath = Join-Path $VaultPath "Templates\SOP.md"
if (-not (Test-Path $sopPath)) {
    Set-Content -Path $sopPath -Value $sopTemplate -Encoding UTF8
    Write-Host "  [+] Templates/SOP.md" -ForegroundColor Green
}

# ── Criar notas iniciais dos projetos ──
Write-Host ""
Write-Host "  Criando notas dos projetos..." -ForegroundColor Yellow

$carpoNote = @"
---
created: $(Get-Date -Format "yyyy-MM-dd")
tags:
  - projeto
  - ecommerce
  - carpo-comfort
---

# Carpo Comfort

## Overview
- **Status**: Configurado e funcionando
- **Tipo**: E-commerce BR - Fluxo Advertorial -> Checkout
- **Plataforma de Ads**: Meta (Facebook CAPI)

## Infraestrutura
- **Advertorial**: carpocomfort.com
- **Checkout**: pagamento.carpocomfort.com (Luna)
- **GTM Web**: Container configurado com tag index
- **sGTM**: Hospedado na Stape (track.carpocomfort.com)
- **Stape Store**: Ativo - grava xcod, fbp, fbc, ip, user_agent

## Fluxo de Tracking
1. Usuario acessa advertorial (carpocomfort.com)
2. Tag index no GTM Web gera cookie xcod
3. Stape Store Writer grava dados no page_view
4. Usuario completa compra no checkout Luna
5. Webhook sale_approved -> sGTM -> Stape Store Lookup -> Meta CAPI Purchase

## Parametro de Stitching
- **xcod**: Cookie index gerado pela tag HTML Personalizado index no GTM Web

## Status
- Container GTM configurado
- Stape Store Writer funcionando
- Webhook Luna -> sGTM -> Purchase funcionando
"@

$carpoPath = Join-Path $VaultPath "Projects\Carpo Comfort\Carpo Comfort.md"
if (-not (Test-Path $carpoPath)) {
    Set-Content -Path $carpoPath -Value $carpoNote -Encoding UTF8
    Write-Host "  [+] Projects/Carpo Comfort/Carpo Comfort.md" -ForegroundColor Green
}

$neroNote = @"
---
created: $(Get-Date -Format "yyyy-MM-dd")
tags:
  - projeto
  - ecommerce
  - nerosense
---

# NeroSense

## Overview
- **Status**: Em configuracao
- **Tipo**: E-commerce BR - Fluxo 4 etapas, 3 dominios
- **Plataforma de Ads**: Meta (Facebook CAPI)

## Fluxo Completo (4 etapas)
1. portalneuropatia.com (advertorial, Webflow/Netlify)
2. neurosenseloja.com (loja)
3. lp.neurosenseloja.com (LP com UTMs)
4. pagamento.neurosenseloja.com (checkout Luna)
   - Product ID: ca6e2ff6-2cce-11f1-b2a5-46da4690ad53

## O que precisa trocar no GTM Web
- [ ] Variavel FB Pixel -> pixel do NeroSense
- [ ] Variavel GA4 ID -> novo Measurement ID
- [ ] Tag index -> dominio dinamico
- [ ] Trigger begin_checkout -> pagamento.neurosenseloja.com
- [ ] Criar variavel FB TOKEN no sGTM para NeroSense

## Proximos Passos
- [ ] Instalar snippet GTM nas 3 paginas
- [ ] Fornecer GTM ID do container NeroSense
- [ ] Configurar webhook Luna para NeroSense
- [ ] Testar fluxo completo

## Sistema Pixel Dinamico
- fb_pixel e fb_token gravados no Stape Store Writer (tag 03_BancoDados)
- Recuperados via Lookup no webhook
- Tag 04_SalesApproved usa variaveis dinamicas
"@

$neroPath = Join-Path $VaultPath "Projects\NeroSense\NeroSense.md"
if (-not (Test-Path $neroPath)) {
    Set-Content -Path $neroPath -Value $neroNote -Encoding UTF8
    Write-Host "  [+] Projects/NeroSense/NeroSense.md" -ForegroundColor Green
}

# ── SOP Novo Produto ──
$sopNovoProduto = @"
---
created: $(Get-Date -Format "yyyy-MM-dd")
tags:
  - sop
  - ecommerce
  - setup
---

# SOP: Configurar Novo Produto E-commerce

## Pre-requisitos
- Advertorial HTML pronto
- Checkout Luna configurado com product ID
- Pixel do Facebook criado
- Token do Facebook gerado

## Passo a Passo

### 1. Criar Container GTM Web
- Importar JSON do Carpo Comfort como base
- Trocar variavel FB Pixel para o do novo produto
- Trocar variavel GA4 ID para novo Measurement ID
- Ajustar tag index para dominio dinamico
- Ajustar trigger begin_checkout para novo dominio

### 2. Configurar sGTM
- Criar variavel FB TOKEN no sGTM para novo produto
- Transport URL mantem track.carpocomfort.com
- Stape Store Writer ja esta configurado

### 3. Instalar GTM nas Paginas
- Adicionar snippet GTM no head de todas as paginas
- Verificar se os comentarios do GTM existem no HTML
- Testar carregamento do snippet

### 4. Configurar Webhook Luna
- Acessar painel Luna
- Configurar webhook sale_approved
- Apontar para endpoint do sGTM
- Incluir xcod no payload

### 5. Testar Fluxo Completo
- [ ] Acessar advertorial - verificar page_view no GTM
- [ ] Verificar xcod sendo gerado e passado entre paginas
- [ ] Completar compra teste - verificar webhook
- [ ] Verificar Purchase no Events Manager do Facebook
- [ ] Conferir parametros: value, currency, content_ids
"@

$sopNewPath = Join-Path $VaultPath "SOPs\SOP - Novo Produto E-commerce.md"
if (-not (Test-Path $sopNewPath)) {
    Set-Content -Path $sopNewPath -Value $sopNovoProduto -Encoding UTF8
    Write-Host "  [+] SOPs/SOP - Novo Produto E-commerce.md" -ForegroundColor Green
}

# ── Nota de index dos agentes ──
$agentIndex = @"
---
created: $(Get-Date -Format "yyyy-MM-dd")
tags:
  - jarvis
  - agents
---

# Agent Index

## Agentes Disponiveis

### Researcher
- **Role**: Pesquisa profunda
- **Capabilities**: web_search, analise de documentos, sumarizacao
- **Profile**: [[JARVIS/Agents/Researcher]]

### Strategist
- **Role**: Planejamento estrategico
- **Capabilities**: analise, planejamento, avaliacao de risco
- **Profile**: [[JARVIS/Agents/Strategist]]

### Writer
- **Role**: Criacao de conteudo
- **Capabilities**: escrita, edicao, adaptacao de tom
- **Profile**: [[JARVIS/Agents/Writer]]

### Analyst
- **Role**: Analise de dados
- **Capabilities**: analise de dados, deteccao de tendencias, relatorios
- **Profile**: [[JARVIS/Agents/Analyst]]

### Developer
- **Role**: Desenvolvimento
- **Capabilities**: arquitetura, code review, debugging
- **Profile**: [[JARVIS/Agents/Developer]]

## Como Usar
- Diga: "Ask the researcher to analyze X"
- Diga: "Have the writer draft a description for Y"
- Diga: "Agent status" para ver resumo

## Metricas Globais
_Atualizadas automaticamente pelo JARVIS_
"@

$agentIndexPath = Join-Path $VaultPath "JARVIS\Agents\Agent Index.md"
if (-not (Test-Path $agentIndexPath)) {
    Set-Content -Path $agentIndexPath -Value $agentIndex -Encoding UTF8
    Write-Host "  [+] JARVIS/Agents/Agent Index.md" -ForegroundColor Green
}

# ── Resultado ──
Write-Host ""
Write-Host "  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Cyan
Write-Host "  Vault configurado com sucesso!" -ForegroundColor Green
Write-Host "  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Caminho: $VaultPath" -ForegroundColor White
Write-Host ""

# Contar o que foi criado
$noteCount = (Get-ChildItem -Path $VaultPath -Filter "*.md" -Recurse).Count
$folderCount = (Get-ChildItem -Path $VaultPath -Directory -Recurse).Count

Write-Host "  $folderCount pastas criadas" -ForegroundColor DarkCyan
Write-Host "  $noteCount notas criadas" -ForegroundColor DarkCyan
Write-Host ""
Write-Host "  Proximo passo:" -ForegroundColor Yellow
Write-Host "  1. Abra o Obsidian e selecione este vault" -ForegroundColor White
Write-Host "  2. Ative os plugins: Daily notes, Calendar" -ForegroundColor White
Write-Host "  3. Inicie o JARVIS (start_jarvis.bat)" -ForegroundColor White
Write-Host ""
