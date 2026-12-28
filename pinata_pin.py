#!/usr/bin/env python3
"""
Pin remoto dos snapshots IPFS no Pinata.

O CID nao muda ao pinar em outro no — o Pinata passa a ser mais um provider
do mesmo conteudo, e os gateways publicos (ipfs.filebase.io, Tezos Domains etc.)
conseguem baixar os blocos mesmo quando o no local esta atras de NAT.

Apenas o snapshot mais recente fica pinado: ao pinar um novo CID, todos os
demais sao despinnados automaticamente. Snapshots antigos continuam
acessiveis localmente pelo app Flask (/arquivo), sem ocupar espaco no Pinata.

Credenciais (nunca commitar):
    PINATA_API_KEY=...
    PINATA_API_SECRET=...

Configure em um arquivo .env na raiz do projeto ou como variaveis de ambiente.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import requests

from snapshot_archive import CID_PATTERN, get_snapshots_dir

ROOT_DIR = Path(__file__).resolve().parent
STATE_FILE = ROOT_DIR / "pinata_pins.json"
PINATA_API = "https://api.pinata.cloud"
PINATA_UPLOADS = "https://uploads.pinata.cloud"
REQUEST_TIMEOUT = 120
SLEEP_BETWEEN_REQUESTS = 1.0


def load_dotenv() -> None:
    """Carrega KEY=VALUE do .env sem sobrescrever variaveis ja definidas."""
    env_path = ROOT_DIR / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def get_credentials() -> tuple[str, str] | None:
    load_dotenv()
    api_key = os.getenv("PINATA_API_KEY", "").strip()
    api_secret = os.getenv("PINATA_API_SECRET", "").strip()
    if not api_key or not api_secret:
        return None
    return api_key, api_secret


def get_jwt() -> str | None:
    load_dotenv()
    jwt = os.getenv("PINATA_JWT", "").strip()
    return jwt or None


def _api_request(method: str, path: str, api_key: str, api_secret: str, payload: dict | None = None):
    url = f"{PINATA_API}{path}"
    headers = {
        "pinata_api_key": api_key,
        "pinata_secret_api_key": api_secret,
        "Content-Type": "application/json",
    }
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")[:500]
        return error.code, {"error": body}
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return 0, {"error": str(error)}


def _pinning_headers() -> dict[str, str]:
    """Auth para a API /pinning/*: prefere API key/secret, senao JWT (Bearer)."""
    creds = get_credentials()
    if creds:
        return {
            "pinata_api_key": creds[0],
            "pinata_secret_api_key": creds[1],
            "Content-Type": "application/json",
        }
    jwt = get_jwt()
    if jwt:
        return {"Authorization": f"Bearer {jwt}", "Content-Type": "application/json"}
    return {}


def _pinning_request(method: str, path: str, payload: dict | None = None):
    headers = _pinning_headers()
    if not headers:
        return 0, {"error": "sem credenciais Pinata"}
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        f"{PINATA_API}{path}", data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        try:
            return error.code, json.loads(body)
        except ValueError:
            return error.code, {"error": body}
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return 0, {"error": str(error)}


def pin_by_hash(api_key: str, api_secret: str, cid: str, name: str) -> tuple[bool, str]:
    """Pede ao Pinata para buscar o CID na rede IPFS e reter os blocos."""
    status, body = _pinning_request(
        "POST",
        "/pinning/pinByHash",
        {"hashToPin": cid, "pinataMetadata": {"name": name}},
    )
    if status == 200 and body.get("status") in {"new", "already_pinned", "pinning", "prechecking", "pinned"}:
        return True, body.get("status", "ok")
    return False, f"HTTP {status}: {body.get('error', body)}"


def unpin_by_hash(api_key: str, api_secret: str, cid: str) -> tuple[bool, str]:
    """Remove o pin de um CID no Pinata (o conteudo continua existindo na rede)."""
    status, body = _pinning_request(
        "DELETE",
        "/pinning/unpin",
        {"hashes": [cid]},
    )
    if status == 200:
        return True, "unpinned"
    # 404 = nao estava pinado; trata como sucesso para idempotencia
    if status == 404:
        return True, "nao estava pinado"
    return False, f"HTTP {status}: {body.get('error', body)}"


def pin_directory(jwt: str, directory: Path, name: str) -> tuple[bool, str, str | None]:
    """
    Faz upload do diretorio inteiro para o Pinata via API v3 (fileArray).

    Diferente do pinByHash, nao depende do no local ser alcancavel — o
    conteudo vai direto do disco. Retorna (ok, detalhe, cid_retorno).
    """
    files_on_disk = [p for p in sorted(directory.rglob("*")) if p.is_file()]
    if not files_on_disk:
        return False, "diretorio vazio", None

    file_handles = []
    try:
        for path in files_on_disk:
            rel = path.relative_to(directory).as_posix()
            file_handles.append(("file", (rel, open(path, "rb"))))

        response = requests.post(
            f"{PINATA_UPLOADS}/v3/files",
            headers={"Authorization": f"Bearer {jwt}"},
            files=file_handles,
            data={
                "network": "public",
                "name": name,
            },
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as error:
        return False, f"erro de rede: {error}", None
    finally:
        for _, (_, handle) in file_handles:
            try:
                handle.close()
            except Exception:
                pass

    try:
        body = response.json()
    except ValueError:
        return False, f"HTTP {response.status_code}: resposta invalida", None

    data = body.get("data", body) if isinstance(body, dict) else {}
    if response.status_code in (200, 201) and data.get("cid"):
        return True, "uploaded", data["cid"]
    return False, f"HTTP {response.status_code}: {str(body)[:300]}", None


SNAPSHOT_SLUG_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{6}$")


def unpin_stale_v3_files(jwt: str, keep_cid: str) -> int:
    """
    Remove uploads antigos do Pinata (API v3 de files), mantendo apenas o CID
    atual. So apaga arquivos cujo nome tem cara de snapshot do Politicagem,
    para nao tocar em outros arquivos da conta.
    """
    failures = 0
    page_token = None
    seen_tokens = set()
    while True:
        url = f"{PINATA_API}/v3/files/public?limit=100"
        if page_token:
            url += f"&pageToken={page_token}"
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {jwt}"})
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            print(f"[AVISO] Falha ao listar arquivos Pinata: {error}", file=sys.stderr)
            return failures + 1

        files = body.get("data", {}).get("files", [])
        for item in files:
            cid = item.get("cid")
            name = item.get("name") or ""
            file_id = item.get("id")
            if not cid or cid == keep_cid or not file_id:
                continue
            if not SNAPSHOT_SLUG_RE.match(name):
                continue
            delete_req = urllib.request.Request(
                f"{PINATA_API}/v3/files/public/{file_id}",
                headers={"Authorization": f"Bearer {jwt}"},
                method="DELETE",
            )
            try:
                with urllib.request.urlopen(delete_req, timeout=REQUEST_TIMEOUT) as resp:
                    resp.read()
                mark_pinned(cid, name, "unpinned")
                print(f"  Despinado (v3): {name} {cid}")
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                print(f"  [AVISO] Falha ao despin {name}: {error}", file=sys.stderr)
                failures += 1
            time.sleep(SLEEP_BETWEEN_REQUESTS)

        next_token = body.get("data", {}).get("next_page_token")
        if not next_token or next_token in seen_tokens:
            break
        seen_tokens.add(next_token)
        page_token = next_token
    return failures


def list_pinned() -> dict:
    """Lista o que ja foi pinado, segundo nosso arquivo de estado local."""
    if not STATE_FILE.is_file():
        return {}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def mark_pinned(cid: str, name: str, status: str) -> None:
    data = list_pinned()
    data[cid] = {"name": name, "status": status, "pinned_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    STATE_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


ACTIVE_STATUSES = {"new", "already_pinned", "pinning", "prechecking", "pinned", "uploaded"}


def pinned_cids() -> list[str]:
    """CIDs que constam como pinados no nosso estado local."""
    return [
        cid
        for cid, info in list_pinned().items()
        if isinstance(info, dict) and info.get("status") in ACTIVE_STATUSES
    ]


def unpin_all_except(api_key: str, api_secret: str, keep_cid: str) -> int:
    """Despina todos os CIDs pinados exceto o informado. Retorna falhas."""
    failures = 0
    for cid in pinned_cids():
        if cid == keep_cid:
            continue
        ok, detail = unpin_by_hash(api_key, api_secret, cid)
        if ok:
            mark_pinned(cid, "", "unpinned")
            print(f"  Despinado: {cid}")
        else:
            print(f"  [AVISO] Falha ao despin {cid}: {detail}", file=sys.stderr)
            failures += 1
        time.sleep(SLEEP_BETWEEN_REQUESTS)
    return failures


def collect_snapshot_cids() -> list[tuple[str, str]]:
    """Retorna [(cid, slug)] de todos os snapshots com CID valido."""
    snapshots_dir = get_snapshots_dir()
    results = []
    if not snapshots_dir.is_dir():
        return results
    for entry in sorted(snapshots_dir.iterdir()):
        metadata_path = entry / "snapshot_metadata.json"
        if not entry.is_dir() or not metadata_path.is_file():
            continue
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        cid = metadata.get("correct_cid")
        if isinstance(cid, str) and CID_PATTERN.match(cid.strip()):
            results.append((cid.strip(), entry.name))
    return results


def cmd_pin(cid: str, name: str, directory: str | None = None) -> int:
    creds = get_credentials()
    jwt = get_jwt()
    if not creds and not jwt:
        print("[AVISO] Credenciais Pinata nao encontradas (.env ou ambiente). Pin ignorado.")
        return 0
    api_key, api_secret = creds if creds else ("", "")

    if directory and jwt:
        dir_path = Path(directory)
        if not dir_path.is_dir():
            print(f"[ERRO] Diretorio nao encontrado: {directory}", file=sys.stderr)
            return 1
        ok, detail, returned_cid = pin_directory(jwt, dir_path, name)
        if ok and returned_cid and returned_cid != cid:
            ok, detail = False, f"CID divergente: pinata={returned_cid} local={cid}"
        if not ok:
            print(f"[ERRO] Upload Pinata falhou para {name}: {detail}", file=sys.stderr)
            mark_pinned(cid, name, f"falhou: {detail}")
            return 1
        mark_pinned(cid, name, "uploaded")
        print(f"[OK] Pinata upload: {cid} ({name})")
    elif creds or jwt:
        ok, detail = pin_by_hash(api_key, api_secret, cid, name)
        if not ok:
            mark_pinned(cid, name, f"falhou: {detail}")
            print(f"[ERRO] Pinata falhou para {cid} ({name}): {detail}", file=sys.stderr)
            return 1
        mark_pinned(cid, name, detail)
        print(f"[OK] Pinata: {cid} ({name}) -> {detail}")
    else:
        print("[ERRO] PINATA_JWT ou PINATA_API_KEY/SECRET necessarios", file=sys.stderr)
        return 1

    unpin_failures = 0
    if creds or jwt:
        unpin_failures += unpin_all_except(api_key, api_secret, cid)
    if jwt:
        unpin_failures += unpin_stale_v3_files(jwt, cid)
    return 1 if unpin_failures else 0


def _write_cid_to_metadata(snapshot_dir: Path, cid: str) -> None:
    """Grava o CID no snapshot_metadata.json (mesmo formato do update_snapshot_cid.sh)."""
    metadata_path = snapshot_dir / "snapshot_metadata.json"
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    gateway = os.getenv("IPFS_GATEWAY_URL", "https://ipfs.filebase.io").rstrip("/")
    metadata["correct_cid"] = cid
    metadata["ipfs_gateway_url"] = f"{gateway}/ipfs/{cid}"
    metadata["local_gateway_url"] = f"http://localhost:8080/ipfs/{cid}"
    metadata["cid_updated_at"] = json.dumps({"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")})
    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")


def latest_snapshot_cid() -> tuple[str, str] | None:
    """CID do snapshot mais recente (snapshots estao ordenados por nome=timestamp)."""
    items = collect_snapshot_cids()
    if not items:
        return None
    cid, name = items[-1]
    return cid, name


def cmd_backfill() -> int:
    creds = get_credentials()
    jwt = get_jwt()
    if not creds and not jwt:
        print("[ERRO] Defina PINATA_API_KEY/SECRET ou PINATA_JWT no .env", file=sys.stderr)
        return 1
    api_key, api_secret = creds if creds else ("", "")

    latest = latest_snapshot_cid()
    if not latest:
        print("Nenhum CID valido encontrado nos snapshots.")
        return 0
    cid, name = latest

    # Garante que apenas o snapshot atual fique pinado no Pinata.
    unpin_failures = unpin_all_except(api_key, api_secret, cid) if (creds or jwt) else 0

    dir_path = get_snapshots_dir() / name
    if dir_path.is_dir() and jwt:
        ok, detail, returned_cid = pin_directory(jwt, dir_path, name)
        if not ok:
            print(f"{name}: FALHOU ({detail})")
            mark_pinned(cid, name, f"falhou: {detail}")
            return 1
        if returned_cid and returned_cid != cid:
            # O metadata ja continha um CID gravado, entao o hash do
            # diretorio atual difere do CID antigo. O CID retornado pelo
            # Pinata e o que esta de fato pinado — adotamos ele como
            # canonico e atualizamos o metadata.
            print(f"{name}: CID do Pinata {returned_cid} difere do metadata {cid}; adotando o do Pinata")
            _write_cid_to_metadata(dir_path, returned_cid)
            cid = returned_cid
        mark_pinned(cid, name, "uploaded")
        print(f"{name}: OK (upload) -> {cid}")
        unpin_failures += unpin_stale_v3_files(jwt, cid)
    elif creds or jwt:
        ok, detail = pin_by_hash(api_key, api_secret, cid, name)
        mark_pinned(cid, name, detail if ok else f"falhou: {detail}")
        print(f"{name}: {'OK' if ok else 'FALHOU'} ({detail})")
        if not ok:
            return 1
    else:
        print("[ERRO] PINATA_JWT ou PINATA_API_KEY/SECRET necessarios", file=sys.stderr)
        return 1
    return 1 if unpin_failures else 0


def main() -> int:
    if len(sys.argv) >= 4 and sys.argv[1] == "pin":
        directory = sys.argv[4] if len(sys.argv) >= 5 else None
        return cmd_pin(sys.argv[2], sys.argv[3], directory)
    if len(sys.argv) >= 2 and sys.argv[1] == "backfill":
        return cmd_backfill()
    print("Uso:")
    print("  python3 pinata_pin.py pin <cid> <nome> [diretorio]")
    print("  python3 pinata_pin.py backfill")
    return 1


if __name__ == "__main__":
    sys.exit(main())
