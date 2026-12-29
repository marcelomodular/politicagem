#!/bin/bash
# Gera o snapshot estatico e faz upload para o IPFS (quando instalado).
# O CID e registrado automaticamente nos metadados via update_snapshot_cid.sh.

set -e

# Impede execucoes simultaneas (timer + manual) de disputar o Pinata e o
# dominio .tez — dois pinata_pin.py paralelos despinam o upload um do outro.
exec 9>"/tmp/politicagem-snapshot.lock"
if ! flock -n 9; then
    echo "[AVISO] Ja existe uma execucao em andamento — abortando."
    exit 0
fi

# Configurações
LIMIT_PER_SOURCE=${LIMIT_PER_SOURCE:-3}
EXTRACT_ARTICLES=${EXTRACT_ARTICLES:-true}
TIMESTAMP=$(date +"%Y-%m-%d-%H%M%S")
SNAPSHOT_DIR="static_snapshots/$TIMESTAMP"

echo "Gerando snapshot estático do Politicagem..."
echo "Timestamp: $TIMESTAMP"
echo "Limite por fonte: $LIMIT_PER_SOURCE"
echo "Extrair artigos: $EXTRACT_ARTICLES"

# Criar diretório se não existir
mkdir -p static_snapshots

# Limpar snapshots incompletos (apenas pasta static/ sem index.html)
for dir in static_snapshots/*/; do
    if [ -d "$dir" ] && [ ! -f "$dir/index.html" ]; then
        rm -rf "$dir"
    fi
done

# Gerar snapshot
if [ -f venv/bin/activate ]; then
    source venv/bin/activate
else
    echo "[AVISO] venv/ nao encontrado - usando python3 do sistema."
fi
if [ "$EXTRACT_ARTICLES" = true ]; then
    python3 snapshot_generator.py --output "$SNAPSHOT_DIR" --limit "$LIMIT_PER_SOURCE"
else
    python3 snapshot_generator.py --output "$SNAPSHOT_DIR" --limit "$LIMIT_PER_SOURCE" --no-extract
fi

# Preservar histórico para o acervo e calendário
echo "Preservando snapshot no arquivo histórico..."


echo "[OK] Snapshot gerado com sucesso!"
echo "Diretório: $SNAPSHOT_DIR"
echo "Arquivo principal: $SNAPSHOT_DIR/index.html"
echo ""

# Upload para IPFS (opcional: continua funcionando mesmo sem o IPFS instalado)
echo "Fazendo upload para IPFS..."
if ! command -v ipfs >/dev/null 2>&1; then
    echo "[AVISO] IPFS nao esta instalado - upload ignorado."
    echo "   Instale em: https://docs.ipfs.io/install/"
    echo "   Depois use: ipfs add -r $SNAPSHOT_DIR"
    exit 0
fi

IPFS_GATEWAY_URL="${IPFS_GATEWAY_URL:-https://ipfs.filebase.io}"
IPFS_OUTPUT=$(ipfs add -r --cid-version 1 "$SNAPSHOT_DIR")
ROOT_CID=$(echo "$IPFS_OUTPUT" | tail -n 1 | awk '{print $2}')

# Pin remoto no Pinata (opcional): torna o CID alcancavel pelos gateways
# publicos mesmo com o no IPFS local atras de NAT. DEVE rodar ANTES do
# update_snapshot_cid.sh, pois o CID precisa cobrir o conteudo pinado —
# gravar o CID no metadata depois do add ja altera o hash do diretorio.
if [ -f "./pinata_pin.py" ] && [ -n "$ROOT_CID" ]; then
    python3 -u ./pinata_pin.py pin "$ROOT_CID" "$(basename "$SNAPSHOT_DIR")" "$SNAPSHOT_DIR" || true
fi

# Registrar automaticamente o CID nos metadados para que o calendário de edições o reconheça
if [ -f "./update_snapshot_cid.sh" ] && [ -n "$ROOT_CID" ]; then
    ./update_snapshot_cid.sh "$SNAPSHOT_DIR" "$ROOT_CID" >/dev/null 2>&1 || true
fi

# Atualizar o dominio .tez (Tezos Domains) para o novo CID, se configurado.
# Requer TEZOS_SECRET_KEY no .env e node_modules instalados em tezos/.
if [ -f "./tezos/update_domain.js" ] && [ -d "./tezos/node_modules" ] && [ -n "$ROOT_CID" ]; then
    (cd tezos && node update_domain.js "$ROOT_CID") || true
fi

echo "[OK] Upload concluído!"
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "CID DO SNAPSHOT (USE ESTE PARA ATUALIZAR SEU DOMÍNIO):"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "   $ROOT_CID"
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "Links para acessar:"
echo "   Gateway IPFS: $IPFS_GATEWAY_URL/ipfs/$ROOT_CID"
echo "   Gateway local: http://localhost:8080/ipfs/$ROOT_CID"
echo ""
echo "Próximos passos:"
echo "   1. Revise o conteúdo no link acima"
echo "   2. Atualize seu domínio .eth/.tezos com o CID: $ROOT_CID"
echo "   3. Pin o CID para não perder: ipfs pin add $ROOT_CID"
echo ""