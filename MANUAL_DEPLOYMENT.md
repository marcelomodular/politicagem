# Deployment Manual do Politicagem para IPFS

## Geração Automática de Snapshot

O snapshot estático é gerado automaticamente pelo script:

```bash
./generate_snapshot.sh
```

Ou manualmente:
```bash
python3 snapshot_generator.py --output static_snapshots/2026-09-02-120000 --limit 5
```

**Opções:**
- `--limit N`: Limite de notícias por fonte (default: 5)
- `--no-extract`: Não extrair conteúdo dos artigos (gera apenas index.html)

O `generate_snapshot.sh` aceita as mesmas opções via ambiente:
`LIMIT_PER_SOURCE=2 ./generate_snapshot.sh` ou `EXTRACT_ARTICLES=false ./generate_snapshot.sh`.

**O que é gerado:**
- `index.html`: Snapshot **autocontido** — página única com todas as notícias e o conteúdo completo dos artigos embutido (as matérias expandem dentro da própria página, sem arquivos separados)
- `arquivo.html`: linha do tempo/calendário das edições, também estática
- `snapshot_metadata.json`: Metadata do snapshot
- `static/`: assets estáticos copiados do projeto (favicon etc.)

## Upload Manual para IPFS

### 1. Iniciar daemon IPFS
```bash
ipfs daemon
```

### 2. Upload do snapshot
```bash
cd static_snapshots/2026-09-02-120000
ipfs add -r --cid-version 1 .
```

O comando lista o CID de cada arquivo; **o CID raiz é a última linha** da saída
(o `generate_snapshot.sh` já extrai automaticamente). Com `--cid-version 1` o
CID tem formato `bafy...` (o formato antigo `Qm...` também funciona).

### 3. Fazer pin local (opcional mas recomendado)
```bash
ipfs pin add QmXyZ...
```

### 4. Verificar no gateway
Acesse: `https://ipfs.filebase.io/ipfs/QmXyZ...`

> Se o gateway retornar **502 "Unable to stream content"**, seu nó não está
> alcançável pela internet — veja a seção "Gateway público retorna 502" em
> Troubleshooting abaixo.

## Atualização Manual de Domínios Descentralizados

PARTE 1: P2P Direto no Browser (WebRTC-Direct + WebTransport)

O navegador precisa conseguir estabelecer handshake UDP diretamente com a sua máquina, ou via relay com AutoTLS.

1. Configurar listeners de Swarm no Kubo

Adicione suporte a WebRTC-Direct, WebTransport e WebSocket seguro no seu Kubo:

bash
ipfs config --json Addresses.Swarm '[
  "/ip4/0.0.0.0/tcp/4001",
  "/ip4/0.0.0.0/udp/4001/quic-v1",
  "/ip4/0.0.0.0/udp/4001/quic-v1/webtransport",
  "/ip4/0.0.0.0/udp/4001/webrtc-direct",
  "/ip6/::/tcp/4001",
  "/ip6/::/udp/4001/quic-v1",
  "/ip6/::/udp/4001/quic-v1/webtransport",
  "/ip6/::/udp/4001/webrtc-direct",
  "/ip4/0.0.0.0/tcp/4002/ws",
  "/ip6/::/tcp/4002/ws"
]'
2. Liberar portas no Firewall e Roteador (Crucial para resolver o timeout)

No diagnóstico inicial, o endereço WebRTC era IPv6 e deu timeout (peerconnection opening timed out). O WebRTC e o WebTransport operam em UDP:

No roteador / Firewall local (UFW / iptables):
bash
# Se usar UFW:
sudo ufw allow 4001/udp comment 'IPFS Swarm (QUIC/WebTransport/WebRTC)'
sudo ufw allow 4001/tcp comment 'IPFS Swarm (TCP)'
sudo ufw allow 4002/tcp comment 'IPFS WebSocket'
No roteador (NAT / Port Forwarding para IPv4):
Redirecione a porta 4001 (UDP e TCP) para o IP local da sua máquina.
No roteador (IPv6 Firewall):
Garanta que o firewall de entrada IPv6 não esteja descartando pacotes UDP na porta 4001 para o endereço do host (2804:2664:...).
3. Habilitar AutoTLS e Relay Nativo (Kubo 0.26+)

Para que conexões WebSocket tenham certificado TLS público válido (*.libp2p.direct gerado automaticamente):

bash
ipfs config --json AutoTLS.Enabled true
PARTE 2: Trustless HTTP Gateway com CORS

Este caminho permite que qualquer aplicação web (via fetch ou Helia HTTP retriever) baixe blocos e dados via HTTP/HTTPS sem restrições de browser.

1. Ativar Gateway e CORS no Kubo
bash
# 1. Escutar na porta 8080 (em todas as interfaces ou localmente)
ipfs config --json Addresses.Gateway '["/ip4/0.0.0.0/tcp/8080"]'
# 2. Habilitar cabeçalhos CORS no Gateway
ipfs config --json Gateway.HTTPHeaders.Access-Control-Allow-Origin '["*"]'
ipfs config --json Gateway.HTTPHeaders.Access-Control-Allow-Methods '["GET", "HEAD", "OPTIONS"]'
ipfs config --json Gateway.HTTPHeaders.Access-Control-Allow-Headers '["Content-Type", "Range", "User-Agent", "X-Requested-With"]'
# 3. Habilitar suporte a Trustless Gateway (caso não esteja no default)
ipfs config --json Gateway.PublicGateways '{
  "localhost": {
    "UseSubdomains": false,
    "Paths": ["/ipfs", "/ipns"]
  }
}'
2. Expor com HTTPS (Obrigatório para browsers em produção)

Como browsers modernos bloqueiam requisições HTTP puro vindas de páginas HTTPS (Mixed Content), você precisará de HTTPS no seu gateway.

Opção Caddy (mais simples, gera SSL automático):
caddy
ipfs.seu-dominio.com {
    reverse_proxy localhost:8080
}
Opção Nginx:
nginx
server {
    server_name ipfs.seu-dominio.com;
    listen 443 ssl;
    # certificados ssl aqui...
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
    }
}
Ou Cloudflare Tunnel: Se você estiver em rede doméstica sem IP público estático/portas 80/443 abertas, pode rodar o cloudflared apontando para http://localhost:8080.

### Alternativa sem Cloudflare: IPv6 direto

Se sua conexão tem IPv6 público (comum em fibra/5G no Brasil), você pode expor o gateway direto, sem túnel e sem domínio:

```bash
# O gateway já escuta em 0.0.0.0:8080 — basta garantir IPv6 alcançável:
curl "http://[SEU-IPv6]:8080/ipfs/<CID>/"
```

- Use o endereço IPv6 **estável** da interface (o `temporary` muda com privacy extensions). Em `ip -6 addr`, prefira o endereço `mngtmpaddr`/`noprefixroute` ou configure um fixo no roteador.
- Para links permanentes, use um DDNS IPv6 (ex: deSEC, DuckDNS) apontando para o prefixo, já que o IPv6 doméstico costuma ser dinâmico.
- Limitação: HTTP puro em IPv6 funciona, mas se um dia servir o site em HTTPS, o gateway IPFS continuará acessível em HTTP no IPv6 — CORS já está liberado para acesso via `fetch`.
- No projeto, aponte os links das edições para o seu gateway com:
  `export IPFS_GATEWAY_URL="http://[SEU-IPv6]:8080"` antes de rodar `./generate_snapshot.sh` e o `app.py`.
Reiniciando o daemon

Após aplicar as alterações no arquivo de configuração do Kubo:

bash
# Reinicie o daemon para carregar a nova configuração:
ipfs daemon

Para testar se os anúncios multiaddr do seu nó já estão propagando os protocolos WebRTC e WebTransport corretamente:

bash
ipfs id | grep -E "webrtc|webtransport"

(Se o seu daemon estiver rodando como serviço do sistema, em Docker ou com uma variável IPFS_PATH customizada, ajuste o comando ipfs config passando o -c /caminho/do/repo correspondente).

### Para domínio .eth (ENS)

#### Opção 1: Via ENS Manager (Web)
1. Acesse https://manager.ens.domains/
2. Conecte sua carteira Ethereum
3. Selecione seu domínio .eth
4. Vá em "Records" → "Content Hash"
5. Cole o CID no formato: `ipfs://QmXyZ...`
6. Confirme a transação (paga gas em ETH)

#### Opção 2: Via CLI (avançado)
```bash
# Exemplo conceitual - requer configuração web3.py
# Não implementado por segurança
```

### Para domínio .tezos

#### Via Tezos Domains (Web)
1. Acesse https://tezos.domains/
2. Conecte sua carteira Tezos
3. Selecione seu domínio .tezos
4. Edite o registro IPFS
5. Cole o CID no formato: `ipfs://QmXyZ...`
6. Confirme a operação (paga gas em XTZ)

## Agendamento Automático (systemd user timer)

O projeto já vem configurado para rodar 4x ao dia (09h, 12h, 16h e 00h) via
systemd user timer, gerando o snapshot, subindo para o IPFS, pinando no
Pinata e atualizando o CID no domínio `.tez` automaticamente.

```bash
# Status do agendamento
systemctl --user list-timers politicagem-snapshot.timer

# Logs da execução
journalctl --user -u politicagem-snapshot.service -f

# Execução manual (sem esperar o timer)
systemctl --user start politicagem-snapshot.service

# Desativar / reativar
systemctl --user disable --now politicagem-snapshot.timer
systemctl --user enable --now politicagem-snapshot.timer
```

O timer usa `Persistent=true`: se o PC estiver desligado na hora marcada,
a execução acontece na próxima vez que o sistema subir.

### Requisito para a atualização automática do `.tez`

Preencha no `.env` a chave da carteira **dona** do domínio:

```
TEZOS_SECRET_KEY=edsk...
```

O script `tezos/update_domain.js` chama o entrypoint `update_record` do
Tezos Domains via RPC público (não precisa de nó Octez). Cada atualização
custa uma fração de tez — com 4 execuções/dia, alguns poucos tez duram
meses. Para testar sem gastar tez:

```bash
cd tezos && node update_domain.js <cid> --dry-run
```

Se preferir agendar por cron em vez do systemd:

```bash
# Adicionar ao crontab
crontab -e

# 4x ao dia: 09h, 12h, 16h e 00h
0 9,12,16,0 * * * cd /caminho/para/politicagem && ./generate_snapshot.sh >> snapshots.log 2>&1
```

## Verificação

### 1. Verificar snapshot gerado
```bash
ls -la static_snapshots/
cat static_snapshots/<AAAAMMDD-HHMMSS>/snapshot_metadata.json
```

### 2. Verificar upload IPFS
```bash
ipfs ls QmXyZ...
ipfs cat QmXyZ.../index.html
```

### 3. Verificar domínio
```bash
# Para ENS
dig +short TXT _ens.seudominio.eth

# Acesse no navegador
https://seudominio.eth
```

## Segurança

- Nunca commit chaves privadas
- Use variáveis de ambiente para credenciais
- Revise o conteúdo antes do upload
- Teste em ambiente de desenvolvimento primeiro
- Mantenha backup dos snapshots importantes

## Troubleshooting

### Gateway público retorna 502 ("Unable to stream content")

Sintoma: `https://ipfs.filebase.io/ipfs/<CID>` retorna 502 mesmo com o CID pinado e o
daemon rodando. Causa: o gateway acha o provider record mas não consegue
baixar os blocos — o nó não é alcançável pela internet.

Diagnóstico:

```bash
# 1. O conteúdo existe localmente?
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8080/ipfs/<CID>/

# 2. O provider record foi anunciado? (substitua <CID>)
curl -s "https://delegated-ipfs.dev/routing/v1/providers/<CID>" | python3 -m json.tool

# 3. ipfs id mostra endereços NÃO-relay (/p2p-circuit)?
ipfs id | grep -v p2p-circuit
```

Se só houver endereços `/p2p-circuit`, o nó está atrás de NAT/CGNAT e depende
de relay — que é instável para gateways. Soluções, em ordem de preferência:

**a) IPv6 público (funcionou neste projeto):** se `ip -6 addr show scope global`
mostra um endereço global e o IPv6 inbound não é filtrado, anuncie o endereço
**estável** (o `mngtmpaddr`, não o `temporary` que rotaciona):

```bash
ipfs config --json Addresses.AppendAnnounce '[
  "/ip6/SEU-IPv6-ESTAVEL/tcp/4001",
  "/ip6/SEU-IPv6-ESTAVEL/tcp/4002/ws",
  "/ip6/SEU-IPv6-ESTAVEL/udp/4001/quic-v1",
  "/ip6/SEU-IPv6-ESTAVEL/udp/4001/quic-v1/webtransport"
]'
systemctl --user restart ipfs   # ou reinicie o daemon
ipfs provide once /ipfs/<CID>   # re-anuncia o CID na hora
```

Depois confira se o provider record passou a incluir `/ip6/`:

```bash
curl -s "https://delegated-ipfs.dev/routing/v1/providers/<CID>" | grep -o '/ip6/[^"]*' | head
```

**b) Pin remoto:** Pinata, web3.storage, nft.storage, Filebase — o conteúdo
fica hospedado no serviço e qualquer gateway funciona.

**c) Port forwarding IPv4:** só funciona se o IPv6 do roteador não for
CGNAT. Se o Kubo logar "double NAT" ou "carrier-grade NAT", o port forward
não resolve — sobra IPv6, relay ou pin remoto.

### Snapshot não gera
- Verifique dependências: `pip install -r requirements.txt`
- Verifique conexão com fontes RSS
- Verifique permissões de escrita

### Upload IPFS falha
- Verifique se daemon está rodando: `ipfs id` (ou `systemctl --user status ipfs`)
- Verifique espaço em disco
- Verifique conectividade de rede

### Domínio não atualiza
- Verifique saldo de gas (ETH/XTZ)
- Verifique se você é o owner do domínio
- Verifique se a transação foi confirmada na blockchain
