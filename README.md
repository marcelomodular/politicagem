# Politicagem

Agregador de notícias que reúne em uma única página os principais despachos de
veículos independentes, investigativos, progressistas e de esquerda do Brasil e
América Latina — via RSS, sem banco de dados.

**🌐 Site no ar: https://politicagem.tez.page/**

O site é uma página estática publicada no IPFS e servida pelo domínio Tezos
Domains `politicagem.tez`, atualizada automaticamente **4x ao dia** (09h, 12h,
16h e 00h) por um pipeline que gera o snapshot, sobe pro Pinata e aponta o
domínio on-chain — tudo sem intervenção manual.

---

## Começar do zero (recomendado)

Um comando instala e configura tudo — dependências Python, IPFS, credenciais
Pinata/Tezos e o agendamento:

```bash
git clone https://github.com/marcelomodular/politicagem.git
cd politicagem
python3 onboard_cli.py
```

O onboarding pede em sequência o que for necessário (JWT do Pinata, chave
`edsk` da carteira dona do seu domínio `.tez`, agendamento) e grava tudo no
`.env` local — nenhum segredo vai para o git. Cada clone tem suas próprias
credenciais e pode usar seu próprio domínio.

Opções:

```bash
python3 onboard_cli.py --auto        # instala tudo sem perguntas
python3 onboard_cli.py --skip-ipfs   # pula a configuração do IPFS
```

---

## Publicação automática

A cada execução do timer, o `generate_snapshot.sh` encadeia:

```
snapshot_generator.py → ipfs add → pinata_pin.py → update_snapshot_cid.sh → tezos/update_domain.js
```

1. Gera o snapshot estático em `static_snapshots/<timestamp>/`
2. Faz `ipfs add -r` no daemon Kubo local
3. Sobe o CID para o **Pinata** e des pina os anteriores (estado em
   `pinata_pins.json`) — só o mais recente fica pinado
4. Atualiza `politicagem.tez` on-chain via **Tezos Domains**
   (`web:content_url = ipfs://<CID>/`)

Credenciais ficam no `.env` (nunca commitado, `chmod 600`):

```
PINATA_API_KEY / PINATA_API_SECRET / PINATA_JWT
TEZOS_SECRET_KEY   # edsk... da carteira dona do domínio
TEZOS_DOMAIN       # default: politicagem.tez
IPFS_GATEWAY_URL   # default: https://ipfs.filebase.io
```

No Linux, o `onboard_cli.py` cria o timer systemd
`politicagem-snapshot.timer` (4x/dia). Logs:

```bash
journalctl --user -u politicagem-snapshot.service
```

> **Detalhe Tezos Domains:** o `web:content_url` precisa ser `ipfs://<CID>/` —
> o content service do tez.page só tem provider para os schemes `ipfs`/`ipns`,
> e `web:redirect_url` tem precedência sobre `content_url`. Os valores do data
> map são bytes de `JSON.stringify(valor)` — o script já cuida disso.

### Rodar manualmente

```bash
./generate_snapshot.sh                 # pipeline completo
LIMIT_PER_SOURCE=5 ./generate_snapshot.sh   # mais notícias por fonte
EXTRACT_ARTICLES=false ./generate_snapshot.sh  # snapshot menor
```

---

## Rodar o app localmente

**Pré-requisitos:** Python 3.6+ e pip.

```bash
git clone https://github.com/marcelomodular/politicagem.git
cd politicagem

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

python app.py                   # servidor em http://localhost:5000
python main.py                  # modo terminal (sem servidor)
```

Variáveis opcionais: `HOST` (padrão `127.0.0.1`), `PORT` (padrão `5000`),
`FLASK_DEBUG=1` para debug.

### Versão desktop (Electron)

```bash
cd electron-app
npm install
npm start
```

---

## Funcionalidades

- Tema escuro monocromático
- Seleção aleatória da notícia principal da capa
- Ordenação cronológica por horário de publicação
- Busca por palavra-chave em tempo real
- Agregação via RSS de 49 fontes (`news_sources.json`)
- Múltiplos parágrafos por artigo (extração via readability)
- Modo terminal (sem servidor web)
- **Arquivo em linha do tempo** das edições publicadas, com o CID do IPFS
- **Snapshots estáticos para IPFS** com publicação descentralizada
- Layout responsivo com 4 colunas para desktop

---

## Arquivo & Calendário de edições

O botão **Arquivo**, ao lado da busca, abre a hemeroteca com o **calendário
mensal interativo** e a linha do tempo das edições preservadas. Cada entrada
mostra horário, contagem de despachos e o CID do IPFS quando publicado.

- `/arquivo` — hemeroteca com calendário mensal navegável
- `/api/arquivo` — dados do arquivo em JSON
- `/arquivo/<slug>` — edição estática arquivada (autocontida, sem páginas
  `visualizar/` separadas)

Para registrar o CID de uma edição no acervo:

```bash
./update_snapshot_cid.sh static_snapshots/2026-10-20-175123 QmdBj24h2txArU6j6gcYps7xPSvRD1KB4Rr7FbgTr7YeZn
```

---

## Estrutura do projeto

```
politicagem/
├── app.py                    # Servidor Flask com ordenação cronológica
├── scraper.py                # Lógica de scraping via RSS (carrega news_sources.json)
├── news_sources.json         # Lista de fontes RSS (URL + nome do veículo)
├── main.py                   # Modo terminal
├── snapshot_generator.py     # Gerador de snapshots estáticos para IPFS
├── snapshot_archive.py       # Leitura das edições e montagem da linha do tempo
├── pinata_pin.py             # Upload e gestão de pins no Pinata
├── security_utils.py         # Utilitários de segurança para URLs
├── onboard_cli.py            # Onboarding: deps, IPFS, credenciais e timer
├── generate_snapshot.sh      # Pipeline completo: snapshot → IPFS → Pinata → Tezos
├── update_snapshot_cid.sh    # Registra o CID do IPFS nos metadados do snapshot
├── requirements.txt          # Dependências Python
├── MANUAL_DEPLOYMENT.md      # Manual de deploy IPFS/gateways
├── static_snapshots/         # Snapshots gerados (uma pasta por edição, gitignored)
├── static/                   # Assets estáticos copiados para cada snapshot
├── templates/
│   ├── index.html            # Interface estilo jornal em masonry cronológico
│   ├── arquivo.html          # Linha do tempo das edições (hemeroteca)
│   └── visualizar.html       # Visualizador avulso
├── tezos/
│   └── update_domain.js      # Atualiza web:content_url do domínio .tez on-chain
├── tests/                    # Testes automatizados (pytest/unittest)
└── electron-app/             # Versão desktop em Electron
```

---

## Contribuindo

Quer adicionar uma nova fonte? Edite `news_sources.json`:

```json
[
  ...
  ["https://exemplo.com.br/feed/", "Nome do Veículo"]
]
```

O `scraper.py` carrega a lista automaticamente — não é preciso editar código
Python.

---

## Licença

MIT — use, modifique e distribua livremente.

---

*"A imprensa é a vista da nação."* — Hipólito da Costa, fundador do
Correio Braziliense (1808)
