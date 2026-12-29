"""Onboarding CLI for Politicagem.

This script introduces the project, installs dependencies, can create
an optional desktop shortcut using the Politicagem icon, and helps
with IPFS setup for static snapshots.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
ELECTRON_DIR = ROOT_DIR / "electron-app"
ICON_ICO_PATH = ELECTRON_DIR / "assets" / "politicagem-p.ico"
LAUNCHER_BAT_PATH = ROOT_DIR / "politicagem-desktop.bat"
GENERATE_SNAPSHOT_SCRIPT = ROOT_DIR / "generate_snapshot.sh"
ENV_MARKER_START = "# >>> politicagem env >>>"
ENV_MARKER_END = "# <<< politicagem env <<<"
IPFS_SERVICE_NAME = "ipfs.service"

ASCII_ART = r"""
PPPP   OOO   L      III  TTTTT  III   CCCC    A     GGG   EEEE  M   M
P   P O   O  L       I     T     I   C       A A   G      E     MM MM
PPPP  O   O  L       I     T     I   C      AAAAA  G GGG  EEE   M M M
P     O   O  L       I     T     I   C      A   A  G   G  E     M   M
P      OOO   LLLLL  III    T    III   CCCC  A   A   GGG   EEEE  M   M
"""


ENV_PATH = ROOT_DIR / ".env"
ENV_EXAMPLE_PATH = ROOT_DIR / ".env.example"
TEZOS_DIR = ROOT_DIR / "tezos"
UPDATE_DOMAIN_SCRIPT = TEZOS_DIR / "update_domain.js"
SNAPSHOT_TIMER_SERVICE = "politicagem-snapshot.service"
SNAPSHOT_TIMER_NAME = "politicagem-snapshot.timer"


def log(message: str) -> None:
    print(message, flush=True)


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    suffix = "[S/n]" if default else "[s/N]"
    valid_yes = {"s", "sim", "y", "yes"}
    valid_no = {"n", "nao", "no"}

    while True:
        answer = input(f"{prompt} {suffix}: ").strip().lower()
        if not answer:
            return default
        if answer in valid_yes:
            return True
        if answer in valid_no:
            return False
        log("Resposta invalida. Digite s ou n.")


def run_command(command: list[str], cwd: Path | None = None) -> None:
    pretty = " ".join(command)
    log(f"\n> Executando: {pretty}")
    subprocess.run(command, cwd=str(cwd) if cwd else None, check=True)


def explain_project() -> None:
    log(ASCII_ART)
    log("Politicagem: agregador de noticias RSS com visual de jornal classico.")
    log("- Nao armazena noticias em banco de dados.")
    log("- Busca os feeds RSS em tempo real, por requisicao.")
    log("- O foco e centralizar fontes em uma leitura unica e rapida.")
    log("- Suporta snapshots estaticos para IPFS (descentralizacao).")
    log("- Acesso via servidor web, terminal ou app desktop (Electron).")


def install_python_dependencies() -> None:
    run_command([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], cwd=ROOT_DIR)


def detect_os() -> str:
    """Detecta o sistema operacional atual."""
    system = platform.system().lower()
    if system == "linux":
        return "linux"
    elif system == "darwin":
        return "macos"
    elif system == "windows":
        return "windows"
    else:
        return "unknown"


def confirm_os() -> str:
    """Confirma o SO detectado e devolve instrucoes especificas dele."""
    detected = detect_os()
    log(f"Sistema operacional detectado: {detected}")
    if detected == "unknown" or not ask_yes_no("Esta correto?", default=True):
        choice = input("Digite o sistema (linux/macos/windows): ").strip().lower()
        if choice in {"linux", "macos", "windows"}:
            return choice
        return detected
    return detected


def print_os_instructions(os_type: str) -> None:
    """Instrucoes praticas por sistema operacional."""
    log("\n--- Notas do seu sistema ---")
    if os_type == "linux":
        log("- Dependencias: pip (venv) e npm; IPFS via servico systemd (--user).")
        log("- Agendamento: timer systemd roda generate_snapshot.sh 4x ao dia.")
        log("- Logs do snapshot: journalctl --user -u politicagem-snapshot.service -f")
        log("- Gateway IPFS local: http://localhost:8080")
    elif os_type == "macos":
        log("- Dependencias: pip e npm; IPFS via 'brew install ipfs' + 'ipfs daemon'.")
        log("- Agendamento: sem systemd — use cron ou launchd para 4x ao dia.")
        log("- Gateway IPFS local: http://localhost:8080")
    elif os_type == "windows":
        log("- Rode no PowerShell ou Git Bash; IPFS via Chocolatey/winget.")
        log("- generate_snapshot.sh precisa de bash (Git Bash funciona).")
        log("- Agendamento: use o Agendador de Tarefas do Windows (nao ha timer).")
        log("- Atalho de area de trabalho: politicagem-desktop.bat")
    else:
        log("- Sistema desconhecido: siga o README e ajuste manualmente.")


def check_ipfs_installed() -> bool:
    """Verifica se o IPFS ja esta instalado."""
    return shutil.which("ipfs") is not None


def detect_ipfs_arch() -> str:
    """Mapeia a arquitetura da maquina para o nome usado nas releases do Kubo."""
    machine = platform.machine().lower()

    if machine in {"x86_64", "amd64"}:
        return "amd64"
    if machine in {"aarch64", "arm64"}:
        return "arm64"
    if machine in {"riscv64"}:
        return "riscv64"

    raise RuntimeError(
        f"Arquitetura '{machine}' sem build oficial do Kubo. "
        "Instale o IPFS manualmente em: https://docs.ipfs.io/install/"
    )


def get_ipfs_release_info() -> dict:
    """
    Descobre a versao mais recente do Kubo (IPFS) e a URL de download.

    Usa a API do GitHub, que e estavel. Se a API falhar, cai para uma
    versao fixa conhecida.
    """
    import json
    import urllib.request

    fallback = {
        "tag": "v0.43.2",
        "url": (
            "https://github.com/ipfs/kubo/releases/download/v0.43.2/"
            "kubo_v0.43.2_linux-amd64.tar.gz"
        ),
    }

    try:
        request = urllib.request.Request(
            "https://api.github.com/repos/ipfs/kubo/releases/latest",
            headers={"User-Agent": "politicagem-onboarding", "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))

        tag = payload.get("tag_name")
        if not tag:
            return fallback

        arch = detect_ipfs_arch()
        wanted = f"kubo_{tag}_linux-{arch}.tar.gz"

        for asset in payload.get("assets", []):
            if asset.get("name") == wanted:
                return {"tag": tag, "url": asset["browser_download_url"]}

        return fallback
    except Exception as error:
        log(f"[AVISO]  Nao foi possivel consultar a API do GitHub: {error}")
        return fallback


def install_ipfs_linux() -> None:
    """Instala IPFS (Kubo) no Linux a partir da release oficial."""
    log("Instalando IPFS (Kubo) no Linux...")

    release = get_ipfs_release_info()
    install_url = release["url"]
    log(f"   Versao: {release['tag']}")
    log(f"   Origem: {install_url}")

    temp_dir = ROOT_DIR / "temp_ipfs_install"
    temp_dir.mkdir(exist_ok=True)
    archive_path = temp_dir / "ipfs.tar.gz"

    try:
        # dist.ipfs.io/dist.ipfs.tech respondem com timeout em varias redes.
        # O GitHub e a fonte mais confiavel para o download do tarball.
        # O -C - retoma downloads interrompidos em vez de recomecar do zero.
        run_command(
            [
                "curl",
                "-fL",
                "-C",
                "-",
                "--retry",
                "5",
                "--retry-delay",
                "3",
                "--retry-all-errors",
                "--connect-timeout",
                "30",
                "--max-time",
                "1800",
                "-o",
                str(archive_path),
                install_url,
            ]
        )

        if not archive_path.is_file() or archive_path.stat().st_size < 1_000_000:
            raise RuntimeError(
                "Download do IPFS falhou ou gerou um arquivo invalido."
            )

        # Verifica o checksum sha512 publicado junto da release antes de extrair.
        sum_path = temp_dir / "ipfs.tar.gz.sha512"
        run_command(
            [
                "curl", "-fsSL", "--retry", "3", "--connect-timeout", "30",
                "-o", str(sum_path), f"{install_url}.sha512",
            ]
        )
        expected = sum_path.read_text(encoding="utf-8").split()[0].strip()
        import hashlib

        digest = hashlib.sha512(archive_path.read_bytes()).hexdigest()
        if digest != expected:
            raise RuntimeError(
                "Checksum SHA512 do pacote IPFS nao confere. Download abortado."
            )
        log("[OK] Checksum SHA512 do IPFS verificado.")

        run_command(["tar", "-xzf", str(archive_path), "-C", str(temp_dir)])

        # As releases novas extraem em "kubo/"; as antigas em "go-ipfs/".
        ipfs_binary = None
        for candidate in ("kubo/ipfs", "go-ipfs/ipfs"):
            path = temp_dir / candidate
            if path.is_file():
                ipfs_binary = path
                break

        if ipfs_binary is None:
            raise RuntimeError("Binario 'ipfs' nao encontrado no pacote extraido.")

        local_bin = Path.home() / ".local" / "bin"
        local_bin.mkdir(parents=True, exist_ok=True)

        target = local_bin / "ipfs"
        shutil.copy(str(ipfs_binary), str(target))
        os.chmod(str(target), 0o755)

        path_had_local_bin = str(local_bin) in os.environ.get("PATH", "")

        # Garante que ~/.local/bin esteja no PATH deste processo para que os
        # comandos 'ipfs init/config' seguintes funcionem mesmo em shells
        # nao-interativos onde o diretorio ainda nao foi adicionado.
        if shutil.which("ipfs") is None:
            os.environ["PATH"] = f"{local_bin}{os.pathsep}{os.environ.get('PATH', '')}"

        log(f"[OK] IPFS instalado em: {target}")
        if not path_had_local_bin:
            log("[AVISO]  Adicione ~/.local/bin ao seu PATH se ainda nao estiver:")
            log("   export PATH=$HOME/.local/bin:$PATH")

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def install_ipfs_macos() -> None:
    """Instala IPFS no macOS usando Homebrew."""
    log("Instalando IPFS no macOS via Homebrew...")
    run_command(["brew", "install", "ipfs"])


def install_ipfs_windows() -> None:
    """Instala IPFS no Windows usando Chocolatey ou Winget."""
    log("Instalando IPFS no Windows...")
    
    # Tentar Chocolatey primeiro
    if shutil.which("choco"):
        run_command(["choco", "install", "ipfs", "-y"])
    # Senao tentar winget
    elif shutil.which("winget"):
        run_command(["winget", "install", "--id", "IPFS.IPFS", "-e"])
    else:
        raise RuntimeError(
            "Nenhum gerenciador de pacotes encontrado (Chocolatey ou Winget). "
            "Instale manualmente em: https://docs.ipfs.io/install/"
        )


def install_ipfs() -> None:
    """Instala IPFS baseado no sistema operacional detectado."""
    if check_ipfs_installed():
        log("[OK] IPFS ja esta instalado.")
        return
    
    os_type = detect_os()
    log(f"Sistema operacional detectado: {os_type}")
    
    if os_type == "linux":
        install_ipfs_linux()
    elif os_type == "macos":
        install_ipfs_macos()
    elif os_type == "windows":
        install_ipfs_windows()
    else:
        raise RuntimeError(f"Sistema operacional nao suportado: {os_type}")


def initialize_ipfs() -> None:
    """Inicializa o IPFS se ainda nao estiver configurado."""
    ipfs_dir = Path.home() / ".ipfs"
    
    if ipfs_dir.exists():
        log("[OK] IPFS ja esta inicializado.")
        return
    
    log("Inicializando IPFS...")
    run_command(["ipfs", "init"])
    log("[OK] IPFS inicializado com sucesso.")


def ipfs_config_set(key: str, value_json: str) -> None:
    """Aplica uma configuracao no Kubo via `ipfs config --json`."""
    run_command(["ipfs", "config", "--json", key, value_json])


def configure_ipfs_gateway() -> None:
    """
    Configura o gateway HTTP do Kubo para acesso pela rede local e
    headers CORS, conforme MANUAL_DEPLOYMENT.md. Idempotente.
    """
    log("Configurando gateway IPFS (0.0.0.0:8080 + CORS)...")

    ipfs_config_set(
        "Addresses.Gateway",
        '["/ip4/0.0.0.0/tcp/8080"]',
    )
    ipfs_config_set(
        "Gateway.HTTPHeaders.Access-Control-Allow-Origin", '["*"]'
    )
    ipfs_config_set(
        "Gateway.HTTPHeaders.Access-Control-Allow-Methods",
        '["GET", "HEAD", "OPTIONS"]',
    )
    ipfs_config_set(
        "Gateway.HTTPHeaders.Access-Control-Allow-Headers",
        '["Content-Type", "Range", "User-Agent", "X-Requested-With"]',
    )
    ipfs_config_set("AutoTLS.Enabled", "true")

    log("[OK] Gateway IPFS configurado. Reinicie o daemon para aplicar:")
    log("     ipfs daemon   (ou systemctl --user restart ipfs)")


def detect_stable_ipv6() -> str | None:
    """
    Retorna o IPv6 global estavel da maquina, se houver.

    Prefere o endereco 'mngtmpaddr' (privacy estavel por MAC); evita o
    'temporary' das privacy extensions, que rotaciona e invalida os
    provider records do IPFS.
    """
    if shutil.which("ip") is None:
        return None

    try:
        output = subprocess.run(
            ["ip", "-6", "addr", "show", "scope", "global"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout
    except Exception:
        return None

    fallback = None
    for line in output.splitlines():
        if "inet6" not in line or "scope global" not in line:
            continue
        addr = line.split()[1].split("/")[0]
        if "mngtmpaddr" in line:
            return addr
        if "temporary" not in line and fallback is None:
            fallback = addr

    return fallback


def configure_ipfs_ipv6_announce() -> None:
    """
    Anuncia o IPv6 estavel no Kubo via Addresses.AppendAnnounce.

    Sem isso, nos que dependem de relay para serem alcancados tem o
    provider record com enderecos mortos e os gateways publicos
    retornam 502 'Unable to stream content'.
    """
    ipv6 = detect_stable_ipv6()
    if not ipv6:
        log("[INFO] Sem IPv6 global estavel; gateway publico dependera de relay.")
        return

    transports = [
        f"/ip6/{ipv6}/tcp/4001",
        f"/ip6/{ipv6}/tcp/4002/ws",
        f"/ip6/{ipv6}/udp/4001/quic-v1",
        f"/ip6/{ipv6}/udp/4001/quic-v1/webtransport",
    ]
    addrs_json = json.dumps(transports)
    ipfs_config_set("Addresses.AppendAnnounce", addrs_json)
    log(f"[OK] IPv6 estavel anunciado no IPFS: {ipv6}")


def ipfs_daemon_running() -> bool:
    """Verifica se o daemon IPFS esta respondendo na API local."""
    try:
        subprocess.run(
            ["ipfs", "id"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
        return True
    except Exception:
        return False


def install_ipfs_service() -> None:
    """
    Cria o servico systemd de usuario que sobe o daemon IPFS no boot
    (somente Linux). Evita gateway fora do ar por daemon parado.
    """
    if detect_os() != "linux":
        log("Servico automatico do IPFS disponivel apenas no Linux.")
        return

    if shutil.which("systemctl") is None:
        log("[AVISO]  systemctl nao encontrado; servico nao criado.")
        return

    ipfs_bin = shutil.which("ipfs")
    if not ipfs_bin:
        raise RuntimeError("Binario 'ipfs' nao encontrado no PATH.")

    unit_dir = Path.home() / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True, exist_ok=True)
    unit_path = unit_dir / IPFS_SERVICE_NAME

    unit_path.write_text(
        f"""[Unit]
Description=IPFS (Kubo) Daemon
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart={ipfs_bin} daemon --enable-gc
Restart=on-failure
RestartSec=5
LimitNOFILE=65536

[Install]
WantedBy=default.target
""",
        encoding="utf-8",
    )

    run_command(["systemctl", "--user", "daemon-reload"])
    run_command(["systemctl", "--user", "enable", "--now", "ipfs.service"])

    # Sem linger, o servico de usuario so roda enquanto houver sessao aberta;
    # apos reboot sem login, o daemon IPFS ficaria fora do ar.
    try:
        run_command(["loginctl", "enable-linger", os.environ.get("USER", "")])
        log("[OK] Linger habilitado: ipfs.service sobe no boot, sem login.")
    except Exception:
        log("[AVISO]  Nao foi possivel habilitar linger; o servico so roda com sessao ativa.")

    # Se o daemon ja estava rodando, aplica a nova configuracao do gateway.
    try:
        run_command(["systemctl", "--user", "try-restart", "ipfs.service"])
    except Exception:
        pass

    log("[OK] Servico ipfs.service criado e habilitado no systemd (usuario).")


def default_gateway_url() -> str:
    """Gateway URL padrao: gateway publico, acessivel de qualquer rede."""
    return "https://ipfs.io"


def shell_profiles() -> list[Path]:
    """Perfis de shell conhecidos para receber as variaveis de ambiente."""
    home = Path.home()
    candidates = [home / ".bashrc", home / ".profile", home / ".zshrc"]
    existing = [p for p in candidates if p.exists()]
    return existing or [home / ".profile"]


def _replace_env_block(content: str, block: str) -> str | None:
    """Substitui o bloco marcado de variaveis, preservando o resto do arquivo."""
    start = content.find(ENV_MARKER_START)
    end = content.find(ENV_MARKER_END)
    if start == -1 or end == -1 or end < start:
        return None

    end += len(ENV_MARKER_END)
    if end < len(content) and content[end] == "\n":
        end += 1

    return content[:start] + block + content[end:]


def configure_shell_env() -> None:
    """
    Grava IPFS_GATEWAY_URL (e HOST/PORT do app) num bloco marcado no
    perfil do shell. Se o bloco ja existir com valores diferentes,
    ele e atualizado (evita configuracao obsoleta apos mudancas de padrao).
    """
    gateway = os.getenv("IPFS_GATEWAY_URL") or default_gateway_url()
    host = os.getenv("HOST", "127.0.0.1")

    block = (
        f"{ENV_MARKER_START}\n"
        f'export IPFS_GATEWAY_URL="{gateway}"\n'
        f'export HOST="{host}"\n'
        f"{ENV_MARKER_END}\n"
    )

    for profile in shell_profiles():
        try:
            content = profile.read_text(encoding="utf-8") if profile.exists() else ""
        except OSError:
            content = ""

        if ENV_MARKER_START in content:
            updated = _replace_env_block(content, block)
            if updated is not None and updated != content:
                profile.write_text(updated, encoding="utf-8")
                log(f"[OK] Variaveis atualizadas em {profile}:")
                log(f"     IPFS_GATEWAY_URL={gateway}")
            else:
                log(f"[OK] Variaveis ja configuradas em {profile}.")
            continue

        prefix = "\n" if content and not content.endswith("\n") else ""
        profile.write_text(content + prefix + "\n" + block, encoding="utf-8")
        log(f"[OK] Variaveis de ambiente gravadas em {profile}:")
        log(f"     IPFS_GATEWAY_URL={gateway}")
        log(f"     HOST={host}")

    log("[AVISO]  Abra um novo terminal (ou rode 'source ~/.bashrc') para carregar.")
    log("     Para usar um gateway proprio, ajuste IPFS_GATEWAY_URL no perfil do shell.")


def make_snapshot_script_executable() -> None:
    """Torna o script de snapshot executavel no Linux/macOS."""
    if os.name != "nt" and GENERATE_SNAPSHOT_SCRIPT.exists():
        run_command(["chmod", "+x", str(GENERATE_SNAPSHOT_SCRIPT)])
        log("[OK] Script generate_snapshot.sh tornado executavel.")


# ---------------------------------------------------------------------------
# Configuracao de credenciais (.env) — Pinata e Tezos Domains
#
# Regras de seguranca (projeto open source):
#  - Segredos sao lidos com getpass (sem eco no terminal) e nunca impressos.
#  - O .env recebe permissao 0600 e ja consta no .gitignore.
#  - Nunca gravamos segredos em arquivos de codigo ou logs.
# ---------------------------------------------------------------------------


def ensure_env_file() -> None:
    """
    Cria o .env a partir do .env.example na primeira execucao.

    Cada clone/instalacao tem seu proprio .env com credenciais proprias —
    o arquivo nunca e versionado (.gitignore) e fica com permissao 0600.
    """
    if ENV_PATH.exists():
        return

    if ENV_EXAMPLE_PATH.is_file():
        shutil.copyfile(str(ENV_EXAMPLE_PATH), str(ENV_PATH))
    else:
        ENV_PATH.write_text("", encoding="utf-8")

    try:
        os.chmod(str(ENV_PATH), 0o600)
    except OSError:
        pass

    log(f"[OK] {ENV_PATH.name} criado a partir do .env.example (permissao 0600).")
    log("     Preencha PINATA_* e TEZOS_SECRET_KEY quando chegar na etapa de configuracao.")


def read_env_values() -> dict[str, str]:
    """Le o .env atual como dict KEY=VALUE (sem sobrescrever com ambiente)."""
    values: dict[str, str] = {}
    if not ENV_PATH.is_file():
        return values
    try:
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    return values


def upsert_env_values(updates: dict[str, str]) -> None:
    """
    Grava/atualiza chaves no .env preservando comentarios e chaves nao
    relacionadas. Remove do dict `updates` o que ja existir identico.
    """
    if not updates:
        return

    lines = (
        ENV_PATH.read_text(encoding="utf-8").splitlines()
        if ENV_PATH.is_file()
        else []
    )

    remaining = dict(updates)
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining and remaining[key]:
                out.append(f"{key}={remaining.pop(key)}")
                continue
        out.append(line)

    for key, value in remaining.items():
        if value:
            out.append(f"{key}={value}")

    ENV_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")
    try:
        os.chmod(str(ENV_PATH), 0o600)
    except OSError:
        pass
    log(f"[OK] Credenciais gravadas em {ENV_PATH} (permissao 0600).")


def ask_secret(prompt: str, allow_empty: bool = False) -> str:
    """Le um segredo sem eco. Nunca e impresso nem logado."""
    import getpass

    while True:
        value = getpass.getpass(f"{prompt}: ").strip()
        if value or allow_empty:
            return value
        if ask_yes_no("Deixar em branco para pular?", default=True):
            return ""


def verify_pinata_credentials(jwt: str = "", api_key: str = "", api_secret: str = "") -> bool:
    """Testa as credenciais Pinata contra /data/testAuthentication."""
    import urllib.request

    headers = {}
    if jwt:
        headers["Authorization"] = f"Bearer {jwt}"
    else:
        headers["pinata_api_key"] = api_key
        headers["pinata_secret_api_key"] = api_secret

    request = urllib.request.Request(
        "https://api.pinata.cloud/data/testAuthentication",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status == 200
    except Exception:
        return False


def configure_pinata() -> None:
    """Coleta credenciais do Pinata e grava no .env, com teste de autenticacao."""
    existing = read_env_values()
    updates: dict[str, str] = {}

    has_jwt = bool(existing.get("PINATA_JWT"))
    has_keys = bool(existing.get("PINATA_API_KEY") and existing.get("PINATA_API_SECRET"))

    if has_jwt or has_keys:
        log("[OK] Pinata ja configurado no .env.")
        if not ask_yes_no("Testar credenciais Pinata agora?", default=True):
            return
        ok = verify_pinata_credentials(
            jwt=existing.get("PINATA_JWT", ""),
            api_key=existing.get("PINATA_API_KEY", ""),
            api_secret=existing.get("PINATA_API_SECRET", ""),
        )
        log("[OK] Credenciais Pinata validas." if ok else "[AVISO] Credenciais Pinata recusadas pelo Pinata.")
        return

    log("\n--- Pinata (pin remoto do snapshot no IPFS) ---")
    log("O JWT (API v3) faz upload direto dos arquivos e e o recomendado.")
    log("API Key + Secret tambem funcionam, mas dependem do no IPFS local.")

    if ask_yes_no("Usar PINATA_JWT?", default=True):
        jwt = ask_secret("Cole o PINATA_JWT (jwt.io -> pinata.cloud)")
        if not jwt:
            return
        updates["PINATA_JWT"] = jwt
        upsert_env_values(updates)
        if verify_pinata_credentials(jwt=jwt):
            log("[OK] PINATA_JWT valido.")
        else:
            log("[AVISO] Pinata recusou o JWT — confira se copiou completo.")
        return

    api_key = ask_secret("PINATA_API_KEY")
    api_secret = ask_secret("PINATA_API_SECRET")
    if not api_key or not api_secret:
        log("[AVISO] Credenciais incompletas; nada foi gravado.")
        return
    updates["PINATA_API_KEY"] = api_key
    updates["PINATA_API_SECRET"] = api_secret
    upsert_env_values(updates)
    if verify_pinata_credentials(api_key=api_key, api_secret=api_secret):
        log("[OK] Credenciais Pinata validas.")
    else:
        log("[AVISO] Pinata recusou as credenciais — confira se copiou completo.")


def install_tezos_dependencies() -> bool:
    """Instala dependencias node do tezos/ (Taquito) se ainda nao existirem."""
    if not UPDATE_DOMAIN_SCRIPT.is_file():
        return False
    if (TEZOS_DIR / "node_modules" / "@taquito").is_dir():
        return True
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    node = shutil.which("node") or shutil.which("node.cmd")
    if not npm or not node:
        log("[AVISO] Node.js/npm nao encontrado; atualizacao do .tez fica manual.")
        return False
    try:
        run_command([npm, "install"], cwd=TEZOS_DIR)
        return True
    except Exception as exc:
        log(f"[AVISO] Falha ao instalar dependencias tezos/: {exc}")
        return False


def verify_tezos_key(domain: str) -> bool:
    """Roda `node update_domain.js --verify-key` para confirmar que a chave e owner do dominio."""
    node = shutil.which("node") or shutil.which("node.cmd")
    if not node or not UPDATE_DOMAIN_SCRIPT.is_file():
        return False
    try:
        result = subprocess.run(
            [node, str(UPDATE_DOMAIN_SCRIPT), "--verify-key"],
            cwd=str(TEZOS_DIR),
            env={**os.environ, "TEZOS_DOMAIN": domain},
            capture_output=True,
            text=True,
            timeout=60,
        )
        for line in (result.stdout + result.stderr).splitlines():
            if line.strip():
                log(f"     {line.strip()}")
        return result.returncode == 0
    except Exception as exc:
        log(f"[AVISO] Nao foi possivel verificar a chave: {exc}")
        return False


def configure_tezos() -> None:
    """Coleta a chave edsk do dominio .tez e grava no .env."""
    existing = read_env_values()
    updates: dict[str, str] = {}

    if existing.get("TEZOS_SECRET_KEY"):
        domain = existing.get("TEZOS_DOMAIN", "politicagem.tez")
        log("[OK] TEZOS_SECRET_KEY ja configurada no .env.")
        if ask_yes_no("Verificar se a chave e dona do dominio agora?", default=True):
            if verify_tezos_key(domain):
                log("[OK] Chave confirmada como owner do dominio.")
            else:
                log("[AVISO] A chave atual falhou na verificacao.")
                if ask_yes_no("Deseja substituir a chave agora?", default=True):
                    _prompt_tezos_key(domain, existing)
        return

    _prompt_tezos_key("politicagem.tez", existing)


def _prompt_tezos_key(domain: str, existing: dict[str, str]) -> None:
    """Pergunta dominio + edsk, grava no .env e verifica o owner on-chain."""
    updates: dict[str, str] = {}

    log("\n--- Tezos Domains (atualizacao automatica do CID) ---")
    log("A chave edsk da carteira DONA do dominio permite atualizar o CID.")
    log("[ATENCAO] Essa chave controla TODO o saldo da carteira. Use uma")
    log("          carteira dedicada com pouco Tezos, nunca a principal.")

    raw_domain = input(f"Dominio Tezos (Enter = {domain}): ").strip() or domain
    # Evita o erro classico de colar a chave edsk no campo do dominio.
    if raw_domain.lower().startswith(("edsk", "tz1", "tz2", "tz3", "kt1")):
        log("[AVISO] Isso parece uma chave/endereco Tezos, nao um dominio.")
        log("         O dominio tem formato 'seunome.tez'. Tente novamente.")
        raw_domain = input(f"Dominio Tezos (Enter = {domain}): ").strip() or domain
    domain = raw_domain

    secret = ask_secret("TEZOS_SECRET_KEY (edsk...)")
    if not secret:
        return
    if not secret.startswith("edsk"):
        if not ask_yes_no("Nao parece uma chave edsk. Gravar mesmo assim?", default=False):
            return

    updates["TEZOS_SECRET_KEY"] = secret
    if domain != "politicagem.tez":
        updates["TEZOS_DOMAIN"] = domain
    upsert_env_values(updates)

    if install_tezos_dependencies():
        if verify_tezos_key(domain):
            log("[OK] Chave confirmada como owner do dominio.")
        else:
            log("[AVISO] A chave NAO corresponde ao owner do dominio (ou a verificacao falhou).")
            log("         Revise TEZOS_SECRET_KEY no .env antes de confiar na automacao.")
    else:
        log("[AVISO] Sem Node.js as dependencias Taquito nao foram instaladas.")
        log("         Rode 'npm install' em tezos/ e verifique com:")
        log("         cd tezos && node update_domain.js --verify-key")


def install_snapshot_timer(os_type: str | None = None) -> None:
    """
    Cria o timer systemd de usuario que roda generate_snapshot.sh
    4x ao dia (09h, 12h, 16h e 00h). Somente Linux.
    """
    if (os_type or detect_os()) != "linux" or shutil.which("systemctl") is None:
        log("Agendamento automatico disponivel apenas no Linux (systemd).")
        return

    home = str(Path.home())
    unit_dir = Path(home) / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True, exist_ok=True)

    service_path = unit_dir / SNAPSHOT_TIMER_SERVICE
    timer_path = unit_dir / SNAPSHOT_TIMER_NAME

    # Se ja existe um timer ativo para este mesmo projeto, nao sobrescreve
    # nem interrompe o agendamento atual sem confirmacao explicita.
    try:
        active_res = subprocess.run(
            ["systemctl", "--user", "is-active", SNAPSHOT_TIMER_NAME],
            capture_output=True,
            text=True,
            timeout=5,
        )
        is_active = active_res.stdout.strip() == "active"
    except Exception:
        is_active = False

    if is_active and service_path.is_file():
        try:
            existing_content = service_path.read_text(encoding="utf-8")
            if str(ROOT_DIR) in existing_content:
                log(f"[OK] Timer {SNAPSHOT_TIMER_NAME} ja esta ativo e aponta para este projeto ({ROOT_DIR}).")
                log("     Nenhuma alteracao necessaria no agendamento.")
                return
            if not ask_yes_no(
                f"Ja existe um timer ativo apontando para outro diretorio. Substituir por {ROOT_DIR}?",
                default=False,
            ):
                log("[OK] Agendamento existente mantido sem alteracoes.")
                return
        except OSError:
            pass

    service_path.write_text(
        f"""[Unit]
Description=Politicagem: gerar snapshot estatico e publicar (IPFS + Pinata + Tezos Domains)

[Service]
Type=oneshot
WorkingDirectory={ROOT_DIR}
Environment="PATH={home}/.local/bin:/usr/local/bin:/usr/bin:/bin"
ExecStart={ROOT_DIR / 'generate_snapshot.sh'}
TimeoutStartSec=3600
""",
        encoding="utf-8",
    )
    timer_path.write_text(
        """[Unit]
Description=Politicagem: snapshot 4x ao dia (09h, 12h, 16h e 00h)

[Timer]
OnCalendar=*-*-* 09,12,16,00:00:00
Persistent=true

[Install]
WantedBy=timers.target
""",
        encoding="utf-8",
    )

    try:
        run_command(["systemctl", "--user", "daemon-reload"])
        run_command(["systemctl", "--user", "enable", "--now", SNAPSHOT_TIMER_NAME])
        log("[OK] Timer de snapshots instalado (09h, 12h, 16h e 00h).")
        log("     Logs: journalctl --user -u politicagem-snapshot.service -f")
    except Exception as exc:
        log(f"[AVISO] Nao foi possivel habilitar o timer: {exc}")


def configure_snapshot_services(os_type: str) -> None:
    """Etapa interativa de credenciais e agendamento de snapshots."""
    existing = read_env_values()
    has_pinata = bool(existing.get("PINATA_JWT") or (existing.get("PINATA_API_KEY") and existing.get("PINATA_API_SECRET")))
    has_tezos = bool(existing.get("TEZOS_SECRET_KEY"))

    log("\n--- Configuracao de snapshots (credenciais proprias deste clone) ---")
    log("Cada instancia usa seu proprio .env: Pinata, dominio .tez e carteira.")

    if not has_pinata and ask_yes_no("Configurar Pinata agora?", default=True):
        configure_pinata()
    elif has_pinata:
        log("[OK] Pinata ja configurado — etapa pulada.")

    if not has_tezos and ask_yes_no("Configurar atualizacao automatica do dominio .tez?", default=True):
        configure_tezos()
    elif has_tezos:
        log("[OK] Tezos ja configurado — etapa pulada.")

    if ask_yes_no("Agendar snapshots automaticos 4x ao dia (09h, 12h, 16h, 00h)?", default=True):
        install_snapshot_timer(os_type)


def install_electron_dependencies() -> None:
    npm_cmd = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm_cmd:
        raise RuntimeError("npm nao encontrado. Instale Node.js para continuar.")
    run_command([npm_cmd, "install"], cwd=ELECTRON_DIR)


def write_launcher_bat() -> None:
    content = """@echo off
cd /d "%~dp0electron-app"
if not exist node_modules (
  echo Dependencias do Electron nao encontradas.
  echo Rode onboarding novamente e instale o Electron.
)
npm start
"""
    LAUNCHER_BAT_PATH.write_text(content, encoding="utf-8")


def powershell_escape(value: str) -> str:
    return value.replace("'", "''")


def create_desktop_shortcut() -> None:
    if os.name != "nt":
        log("Criacao de atalho automatico disponivel apenas no Windows.")
        return

    if not ICON_ICO_PATH.exists():
        raise FileNotFoundError(f"Icone nao encontrado: {ICON_ICO_PATH}")

    write_launcher_bat()

    desktop_dir = Path(os.environ.get("USERPROFILE", "")) / "Desktop"
    if not desktop_dir.exists():
        raise FileNotFoundError(f"Area de Trabalho nao encontrada: {desktop_dir}")

    shortcut_path = desktop_dir / "Politicagem.lnk"
    target_path = LAUNCHER_BAT_PATH

    script = f"""
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut('{powershell_escape(str(shortcut_path))}')
$Shortcut.TargetPath = '{powershell_escape(str(target_path))}'
$Shortcut.WorkingDirectory = '{powershell_escape(str(ROOT_DIR))}'
$Shortcut.IconLocation = '{powershell_escape(str(ICON_ICO_PATH))},0'
$Shortcut.Description = 'Politicagem - agregador RSS sem armazenamento local'
$Shortcut.Save()
"""

    run_command(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ]
    )


def run_onboarding(auto: bool, skip_ipfs: bool = False) -> None:
    explain_project()
    ensure_env_file()

    os_type = detect_os() if auto else confirm_os()
    print_os_instructions(os_type)

    do_python = True
    do_electron = True
    do_ipfs = True
    do_shortcut = os.name == "nt"

    if not auto:
        do_python = ask_yes_no("Instalar dependencias Python agora?", default=True)
        do_electron = ask_yes_no("Instalar dependencias Electron agora?", default=True)
        if not skip_ipfs:
            do_ipfs = ask_yes_no("Instalar e configurar IPFS para snapshots estaticos?", default=True)
        if os.name == "nt":
            do_shortcut = ask_yes_no("Criar atalho na Area de Trabalho?", default=True)

    if do_python:
        install_python_dependencies()
        log("[OK] Dependencias Python instaladas.")

    if do_ipfs:
        try:
            install_ipfs()
            initialize_ipfs()
            make_snapshot_script_executable()
            configure_ipfs_gateway()
            configure_ipfs_ipv6_announce()
            if ipfs_daemon_running():
                log("[OK] Gateway IPFS ativo em http://localhost:8080")
            else:
                log("[INFO] Daemon IPFS parado; o servico abaixo o mantera no ar.")
            install_ipfs_service()
            configure_shell_env()
            log("[OK] IPFS instalado e configurado.")
        except Exception as exc:
            log(f"[AVISO] Nao foi possivel instalar IPFS automaticamente: {exc}")
            log("        Instale manualmente em: https://docs.ipfs.io/install/")

    if not auto and do_ipfs:
        configure_snapshot_services(os_type)

    if do_electron:
        install_electron_dependencies()
        log("[OK] Dependencias Electron instaladas.")

    if do_shortcut:
        create_desktop_shortcut()
        log("[OK] Atalho da Area de Trabalho criado com o icone do Politicagem.")

    log("\n" + "=" * 60)
    log("Onboarding concluido!")
    log("=" * 60)
    log("\nComo usar o Politicagem:")
    log("   Servidor web: python app.py")
    log("   Modo terminal: python main.py")
    log("   App desktop:   cd electron-app && npm start")
    log("\nSnapshots estaticos para IPFS:")
    log("   Gerar snapshot: ./generate_snapshot.sh")
    log("   Ou manualmente: python snapshot_generator.py")
    log("\nCredenciais (Pinata/Tezos) ficam no arquivo .env (nao comitar).")
    log("   Reconfigurar depois: python onboard_cli.py")
    log("\nPara IPFS, o daemon ja sobe automaticamente via servico (Linux).")
    log("   Se precisar iniciar manualmente: ipfs daemon")
    log("   IPFS_GATEWAY_URL foi gravado no seu perfil do shell.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Onboarding CLI do Politicagem - configuracao inicial completa"
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Executa tudo sem perguntas (instala Python, IPFS, Electron e atalho no Windows).",
    )
    parser.add_argument(
        "--skip-ipfs",
        action="store_true",
        help="Pula instalacao do IPFS (apenas Python e Electron).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        run_onboarding(auto=args.auto, skip_ipfs=args.skip_ipfs)
    except subprocess.CalledProcessError as exc:
        log(f"\n[ERRO] Falha ao executar comando (codigo {exc.returncode}).")
        raise SystemExit(exc.returncode) from exc
    except Exception as exc:
        log(f"\n[ERRO] {exc}")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
