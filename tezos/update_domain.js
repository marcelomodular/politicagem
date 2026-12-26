#!/usr/bin/env node
/**
 * Atualiza o registro IPFS do dominio .tez no Tezos Domains.
 *
 * Chama o entrypoint `update_record` do proxy NameRegistry.UpdateRecord
 * (mainnet) preservando endereco, owner e demais chaves do data map —
 * apenas `web:redirect_url` e substituido pelo CID do snapshot recem-publicado.
 *
 * Nao precisa de no Tezos local (Octez): assina localmente com Taquito e
 * injeta a operacao num RPC publico.
 *
 * Uso:
 *   node update_domain.js <cid> [--dry-run] [--force]
 *
 * Variaveis de ambiente (ou .env na raiz do projeto):
 *   TEZOS_SECRET_KEY   chave edsk... da carteira DONA do dominio (obrigatorio)
 *   TEZOS_DOMAIN       dominio a atualizar (default: politicagem.tez)
 *   TEZOS_RPC          RPC Tezos (default: https://rpc.tzbeta.net)
 *   TZKT_API           indexador para leitura do registro (default: https://api.tzkt.io)
 *   UPDATE_RECORD_ADDR contrato proxy (default: mainnet NameRegistry.UpdateRecord)
 */

const fs = require('fs');
const path = require('path');
const { TezosToolkit } = require('@taquito/taquito');
const { InMemorySigner } = require('@taquito/signer');

const ROOT_DIR = path.resolve(__dirname, '..');
const UPDATE_RECORD_ADDR =
  process.env.UPDATE_RECORD_ADDR ||
  'KT1H1MqmUM4aK9i1833EBmYCCEfkbt6ZdSBc'; // NameRegistry.UpdateRecord (mainnet)
// web:content_url alimenta o content service (politicagem.tez.page) e deve
// usar o scheme ipfs:// — o servidor so tem provider para ipfs/ipns.
// web:redirect_url tem precedencia sobre content_url no content service,
// entao e removido do registro para o site ser servido no proprio .tez.page.
const CONTENT_URL = (cid) => `ipfs://${cid}/`;
const REMOVED_KEYS = ['web:redirect_url'];
const ACTIVE_PIN_STATUSES = new Set([
  'new',
  'already_pinned',
  'pinning',
  'prechecking',
  'pinned',
  'uploaded',
]);

function loadDotenv() {
  const envPath = path.join(ROOT_DIR, '.env');
  if (!fs.existsSync(envPath)) return;
  for (const line of fs.readFileSync(envPath, 'utf8').split('\n')) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#') || !trimmed.includes('=')) continue;
    const idx = trimmed.indexOf('=');
    const key = trimmed.slice(0, idx).trim();
    const value = trimmed.slice(idx + 1).trim().replace(/^["']|["']$/g, '');
    if (key && !(key in process.env)) process.env[key] = value;
  }
}

function env(name, fallback = '') {
  return (process.env[name] || fallback).trim();
}

const hex = (s) => Buffer.from(s, 'utf8').toString('hex');

async function fetchDomainRecord(domain, tzktApi) {
  const url = `${tzktApi}/v1/domains/${encodeURIComponent(domain)}`;
  // Sem timeout o fetch() do Node pode esperar indefinidamente e travar o
  // pipeline inteiro ate o TimeoutStartSec do systemd matar o servico.
  const res = await fetch(url, { signal: AbortSignal.timeout(30000) });
  if (!res.ok) {
    throw new Error(`TzKT ${res.status} ao buscar ${domain}: ${await res.text()}`);
  }
  return res.json();
}

function pinStatusFor(cid) {
  const statePath = path.join(ROOT_DIR, 'pinata_pins.json');
  if (!fs.existsSync(statePath)) return null;
  try {
    const state = JSON.parse(fs.readFileSync(statePath, 'utf8'));
    const info = state[cid];
    return info && typeof info === 'object' ? info.status || null : null;
  } catch {
    return null;
  }
}

async function main() {
  const args = process.argv.slice(2);
  const cid = args.find((a) => !a.startsWith('--'));
  const dryRun = args.includes('--dry-run');
  const force = args.includes('--force');
  const verifyKey = args.includes('--verify-key');

  if (!cid && !verifyKey) {
    console.error('Uso: node update_domain.js <cid> [--dry-run] [--force]');
    console.error('     node update_domain.js --verify-key');
    process.exit(1);
  }

  loadDotenv();

  const domain = env('TEZOS_DOMAIN', 'politicagem.tez');
  const rpc = env('TEZOS_RPC', 'https://rpc.tzbeta.net');
  const tzktApi = env('TZKT_API', 'https://api.tzkt.io').replace(/\/$/, '');
  // ipfs.io foi desligado; filebase.io e o gateway que o content server usa.
  const secretKey = env('TEZOS_SECRET_KEY');

  // Verifica se a chave configurada corresponde ao owner do dominio,
  // sem enviar nenhuma operacao. Usado pelo onboarding.
  if (verifyKey) {
    if (!secretKey) {
      console.error('[ERRO] TEZOS_SECRET_KEY nao configurada.');
      process.exit(1);
    }
    const record = await fetchDomainRecord(domain, tzktApi);
    const owner = record.owner && record.owner.address;
    const signer = await InMemorySigner.fromSecretKey(secretKey);
    const pkh = await signer.publicKeyHash();
    if (pkh === owner) {
      console.log(`[OK] Chave valida: ${pkh} e o owner de ${domain}.`);
      process.exit(0);
    }
    console.error(`[ERRO] A chave deriva ${pkh}, mas o owner de ${domain} e ${owner}.`);
    process.exit(1);
  }

  const targetUrl = CONTENT_URL(cid);

  // So publica na chain o que de fato esta pinado no Pinata, para o dominio
  // nunca apontar para um CID que os gateways publicos nao alcancam.
  const pinStatus = pinStatusFor(cid);
  if (pinStatus && !ACTIVE_PIN_STATUSES.has(pinStatus) && !force) {
    console.log(`[AVISO] CID ${cid} consta como "${pinStatus}" no Pinata — atualizacao do dominio ignorada. Use --force para ignorar.`);
    process.exit(0);
  }
  if (!pinStatus) {
    console.log(`[AVISO] CID ${cid} nao encontrado em pinata_pins.json — prosseguindo mesmo assim.`);
  }

  const record = await fetchDomainRecord(domain, tzktApi);
  const owner = record.owner && record.owner.address;
  const address = record.address && record.address.address ? record.address.address : null;
  if (!owner) {
    throw new Error(`Registro de ${domain} sem owner — verifique o dominio no TzKT.`);
  }

  const recordData = record.data || {};
  const unchanged =
    !force &&
    recordData['web:content_url'] === targetUrl &&
    REMOVED_KEYS.every((k) => !(k in recordData));
  if (unchanged) {
    console.log(`[OK] ${domain} ja aponta para ${targetUrl} — nada a fazer.`);
    process.exit(0);
  }

  // Os valores do data map sao bytes de JSON (JSON.stringify antes do hex),
  // conforme o client oficial (@tezos-domains/core). Sem as aspas o indexer
  // devolve value=null e o tez.page nao resolve o dominio.
  const data = {};
  for (const [k, v] of Object.entries(recordData)) {
    if (REMOVED_KEYS.includes(k)) continue;
    data[k] = hex(JSON.stringify(v));
  }
  data['web:content_url'] = hex(JSON.stringify(targetUrl));

  const params = {
    name: hex(domain),
    address,
    owner,
    data,
  };

  console.log(`Dominio: ${domain}`);
  console.log(`Owner:   ${owner}`);
  console.log(`CID:     ${cid}`);
  console.log(`  web:content_url: ${recordData['web:content_url'] || '(vazio)'} -> ${targetUrl}`);
  for (const k of REMOVED_KEYS) {
    if (k in recordData) console.log(`  ${k}: ${recordData[k]} -> (removido)`);
  }

  const tezos = new TezosToolkit(rpc);
  if (!dryRun) {
    if (!secretKey) {
      console.error('[ERRO] TEZOS_SECRET_KEY nao configurada (.env ou ambiente). Operacao nao enviada.');
      process.exit(1);
    }
    tezos.setProvider({ signer: await InMemorySigner.fromSecretKey(secretKey) });
  }

  const contract = await tezos.contract.at(UPDATE_RECORD_ADDR);
  const method = contract.methodsObject.update_record(params);
  const transfer = method.toTransferParams();

  if (dryRun) {
    console.log('[DRY-RUN] Parametros Micheline:');
    console.log(JSON.stringify(transfer.parameter.value, null, 2));
    process.exit(0);
  }

  const op = await method.send();
  const hash = typeof op.hash === 'function' ? op.hash() : op.hash;
  console.log(`[OK] Operacao enviada: ${hash}`);
  try {
    await op.confirmation(1);
    console.log(`[OK] ${domain} agora aponta para ${targetUrl} (tx ${hash})`);
  } catch (error) {
    console.error(`[ERRO] Tx ${hash} nao confirmada ou falhou: ${error.message}`);
    process.exit(1);
  }
}

main().catch((error) => {
  console.error(`[ERRO] ${error.message}`);
  process.exit(1);
});
