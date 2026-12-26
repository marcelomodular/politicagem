
## Sobre o projeto

O **Politicagem** é um agregador de notícias que reúne em uma única página os principais despachos de veículos independentes, investigativos, progressistas e de esquerda do Brasil e América Latina. 

As notícias são buscadas em tempo real via **RSS**, sem armazenamento em banco de dados. Cada visita apresenta uma notícia principal selecionada aleatoriamente, e todas as matérias são ordenadas cronologicamente por horário de publicação.

---

## Funcionalidades


- Tema escuro monocromático
- Seleção aleatória da notícia principal da capa
- Ordenação cronológica por horário de publicação
- Busca por palavra-chave em tempo real
- Agregação via RSS de 49 fontes
- Múltiplos parágrafos por artigo (mínimo 4)
- Modo terminal (sem servidor web)
- Visualização completa de artigos via scraping
- Layout responsivo com 4 colunas para desktop
- Correção de quebra de texto em colunas
- **Arquivo em linha do tempo** das edições já publicadas, com o CID do IPFS
- **Geração de snapshots estáticos para IPFS** (descentralização)

---

## Snapshots estáticos e IPFS

O Politicagem agora suporta geração de snapshots estáticos que podem ser publicados no IPFS para acesso descentralizado.

### Gerar snapshot estático

```bash
# Gerar snapshot com extração de artigos
python snapshot_generator.py

# Com opções personalizadas
python snapshot_generator.py --output meu_snapshot --limit 10

# Sem extração de artigos (apenas página principal)
python snapshot_generator.py --no-extract
```

### Upload para IPFS

O script `generate_snapshot.sh` automatiza todo o processo:

```bash
./generate_snapshot.sh
```

Este script:
1. Gera o snapshot estático
2. Faz upload para IPFS
3. Retorna o CID para configurar seu domínio

Opções via variáveis de ambiente (útil para snapshots menores, que gateways
conseguem baixar com mais facilidade atrás de NAT):

```bash
# 2 notícias por fonte em vez de 5
LIMIT_PER_SOURCE=2 ./generate_snapshot.sh

# Sem extrair conteúdo dos artigos (HTML bem menor)
EXTRACT_ARTICLES=false ./generate_snapshot.sh
```

### Pré-requisitos para IPFS

**Nota:** O IPFS não é uma dependência Python, mas uma ferramenta externa.

- IPFS instalado e rodando: https://docs.ipfs.io/install/
- Nó IPFS iniciado: `ipfs daemon`

### Acessar via IPFS

Após o upload, você pode acessar via:
- Gateway público: `https://ipfs.filebase.io/ipfs/<CID>`
- Gateway local: `http://localhost:8080/ipfs/<CID>`
- **Gateway próprio**: configure `IPFS_GATEWAY_URL` para apontar para o seu gateway, ex:
  `IPFS_GATEWAY_URL=http://localhost:8080 ./generate_snapshot.sh`
  (a mesma variável é usada pelo `app.py` na rota `/arquivo`)

Para configurar domínios descentralizados (.eth, .tezos), use o CID retornado.

> **Nota sobre reachability:** gateways públicos só conseguem baixar o conteúdo
> se o seu nó for alcançável pela internet. Se você está atrás de NAT/CGNAT e
> seu provedor não dá IPv6, o acesso via relay é instável. Com IPv6 público,
> anuncie o endereço estável no Kubo (veja `MANUAL_DEPLOYMENT.md`, seção
> "Gateway público retorna 502").

---

## Tecnologias

- **Python 3** + **Flask** — servidor web
- **feedparser** — leitura de feeds RSS
- **requests** — requisições HTTP
- **beautifulsoup4** — parsing HTML
- **python-dateutil** — manipulação de datas
- **readability-lxml** — extração de conteúdo de páginas web
- **lxml_html_clean** — compatibilidade com Python 3.13+
- **Jinja2** — templates HTML (geração de snapshots estáticos)
- **IPFS** — rede descentralizada para publicação de snapshots (instalação externa)
- **Google Fonts** — UnifrakturMaguntia, IM Fell English, Playfair Display, Libre Baskerville
- **HTML/CSS** — design vintage responsivo com tema escuro monocromático

---

## Como rodar localmente

**Pré-requisitos:** Certifique-se de ter o Python 3 (versão 3.6 ou superior) e o pip instalados no seu sistema.

**Nota de compatibilidade:** O projeto foi testado e funciona com Python 3.13. As dependências foram atualizadas para garantir compatibilidade com versões mais recentes do Python.

### 1. Clone o repositório

```bash
git clone https://github.com/marcelomodular/politicagem
cd politicagem
```

### 2. Crie um ambiente virtual (recomendado)

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux / macOS
source venv/bin/activate
```

### 3. Instale as dependências

```bash
pip install -r requirements.txt
```

### 4. Inicie o servidor

```bash
python app.py
```

Acesse **http://localhost:5000** no navegador.

Variáveis opcionais: `HOST` (padrão `127.0.0.1`) e `PORT` (padrão `5000`),
`FLASK_DEBUG=1` para debug.

### Modo terminal (sem servidor)

Para ver as notícias direto no terminal:

```bash
python main.py
```

---

## Versão desktop (Electron)

Também existe uma versão desktop em `electron-app/`.

```bash
cd electron-app
npm install
npm start
```

---

## Estrutura do projeto

```
politicagem/
├── app.py                    # Servidor Flask com ordenação cronológica e seleção aleatória
├── scraper.py                # Lógica de scraping via RSS (carrega news_sources.json)
├── news_sources.json         # Lista de fontes RSS (URL + nome do veículo)
├── main.py                   # Modo terminal
├── snapshot_generator.py     # Gerador de snapshots estáticos para IPFS
├── snapshot_archive.py       # Leitura das edições e montagem da linha do tempo
├── security_utils.py         # Utilitários de segurança para URLs
├── onboard_cli.py            # Onboarding: instala deps, IPFS, serviço systemd e atalho
├── requirements.txt          # Dependências Python
├── README.md                 # Esta documentação
├── MANUAL_DEPLOYMENT.md      # Manual de deploy IPFS/gateways
├── LICENSE                   # Licença MIT
├── .gitignore                # Arquivos ignorados pelo Git
├── generate_snapshot.sh      # Gera snapshot, faz upload IPFS e registra o CID
├── update_snapshot_cid.sh    # Registra o CID do IPFS nos metadados do snapshot
├── static_snapshots/         # Snapshots estáticos gerados (uma pasta por edição)
├── static/                   # Assets estáticos copiados para cada snapshot
├── templates/
│   ├── index.html            # Interface estilo jornal em masonry cronológico; matérias expandem in-place
│   ├── arquivo.html          # Linha do tempo das edições (hemeroteca + calendário)
│   └── visualizar.html       # Visualizador avulso (rota /visualizar do app dinâmico)
├── tests/                    # Testes automatizados (pytest/unittest)
└── electron-app/             # Versão desktop em Electron
```

---

## Arquivo & Calendário de edições

O botão **Arquivo**, ao lado da busca, abre a hemeroteca com o **calendário mensal interativo**
e a linha do tempo das edições preservadas (sem exclusão automática das anteriores). Cada entrada
mostra o horário, contagem de despachos e matérias arquivadas, além do CID do IPFS quando publicado.

- `/arquivo` — hemeroteca com calendário mensal navegável e linha do tempo
- `/api/arquivo` — dados completos do arquivo e agrupamento de calendário em JSON
- `/arquivo/<slug>` — navegação da edição estática arquivada (edições novas são autocontidas: todo o conteúdo das matérias vai embutido no `index.html`, sem páginas `visualizar/` separadas)


Para registrar o CID de uma edição no acervo:

```bash
./update_snapshot_cid.sh static_snapshots/2026-10-20-175123 QmdBj24h2txArU6j6gcYps7xPSvRD1KB4Rr7FbgTr7YeZn
```

---

## Publicação automática

O `generate_snapshot.sh` encadeia todo o pipeline a cada execução:

```
snapshot_generator.py → ipfs add → pinata_pin.py → update_snapshot_cid.sh → tezos/update_domain.js
```

1. Gera o snapshot estático em `static_snapshots/<timestamp>/`
2. Faz `ipfs add -r` no daemon Kubo local
3. Sobe o CID para o **Pinata** (`pinata_pin.py`) e des pina os anteriores,
   mantendo só o mais recente — estado em `pinata_pins.json`
4. Atualiza `politicagem.tez` on-chain via **Tezos Domains**
   (`web:content_url = ipfs://<CID>/`), para que `https://politicagem.tez.page/`
   sirva sempre a edição mais recente

Credenciais ficam no `.env` (nunca commitado, `chmod 600`):

```
PINATA_API_KEY / PINATA_API_SECRET / PINATA_JWT
TEZOS_SECRET_KEY   # edsk... da carteira dona do domínio
TEZOS_DOMAIN       # default: politicagem.tez
IPFS_GATEWAY_URL   # default: https://ipfs.filebase.io
```

No Linux, o `onboard_cli.py` pode criar o timer systemd
`politicagem-snapshot.timer` (4x/dia: 09h, 12h, 16h e 00h). Logs:
`journalctl --user -u politicagem-snapshot.service`.

> **Atenção:** o `web:content_url` precisa ser `ipfs://<CID>/` — o content
> service do tez.page só tem provider para os schemes `ipfs`/`ipns`, e
> `web:redirect_url` tem precedência sobre `content_url` (se as duas
> existirem, o domínio só redireciona). Os valores do data map são bytes
> de `JSON.stringify(valor)` — o script já cuida disso.

### Múltiplos nós (preparado, ainda não implementado)

A arquitetura já deixa a base para uma federação de nós:

- **Fonte da verdade on-chain**: o `politicagem.tez` aponta para o CID mais
  recente — qualquer nó pode descobrir a última edição resolvendo o domínio
  (via TzKT `api.tzkt.io/v1/domains/politicagem.tez` ou o indexer
  `api.tezos.domains/graphql`).
- **Estado de pins**: `pinata_pins.json` registra CIDs e status no Pinata.
- **Isolamento por clone**: cada instalação tem seu próprio `.env`, gateway,
  domínio e timer — credenciais nunca vão pelo git.

O que falta para nós múltiplos funcionarem de verdade:

- Um mecanismo de descoberta do "último CID" para nós que não são os
  publicadores (ex.: IPNS, ou um arquivo `latest` pinado).
- Regra de coordenação para não haver dois publicadores disputando o mesmo
  domínio/Pinata — hoje, duas máquinas com as mesmas credenciais competem
  pelo "último pinado" e pelo `politicagem.tez`.
- Idealmente, cada clone público teria seu próprio domínio `.tez`.

---

## Contribuindo

Quer adicionar uma nova fonte? Basta editar `news_sources.json` e incluir a URL do feed RSS e o nome do veículo:

```json
[
  ...
  ["https://exemplo.com.br/feed/", "Nome do Veículo"]
]
```

O `scraper.py` carrega essa lista automaticamente na variável `SOURCES` — não é preciso editar código Python.

---

## Licença

MIT — use, modifique e distribua livremente.

---

*"A imprensa é a vista da nação."* — Hipólito da Costa, fundador do Correio Braziliense (1808)



## Onboarding CLI

Para facilitar a primeira configuracao e criar atalho com icone do Politicagem:

```bash
python onboard_cli.py
```

Modo automatico (sem perguntas):

```bash
python onboard_cli.py --auto
```

Pular instalacao do IPFS (apenas Python e Electron):

```bash
python onboard_cli.py --skip-ipfs
```

O onboarding:
- explica a proposta do projeto (agregador RSS sem armazenamento local);
- instala dependencias Python;
- instala e configura IPFS automaticamente (Linux, macOS, Windows);
- torna o script de snapshot executavel;
- instala dependencias Electron;
- cria atalho na Area de Trabalho (Windows) usando o icone `electron-app/assets/politicagem-p.ico`;
- cria o `.env` a partir do `.env.example` com permissao restrita;
- configura credenciais Pinata e Tezos Domains (com verificacao on-chain da chave);
- oferece o agendamento dos snapshots 4x ao dia (systemd no Linux).
