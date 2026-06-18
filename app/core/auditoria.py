import hashlib
import json
import os
import platform
import socket
import sys
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.version import APP_BUILD, APP_NAME, APP_RELEASE_DATE, APP_VERSION


def agora_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def sha256_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def caminho_base_execucao() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _metadados_app() -> dict[str, str]:
    return {
        "app": APP_NAME,
        "versao": APP_VERSION,
        "build": APP_BUILD,
        "release_date": APP_RELEASE_DATE,
        "python": platform.python_version(),
        "maquina": socket.gethostname(),
        "usuario": os.environ.get("USERNAME") or os.environ.get("USER") or "",
    }


class AuditoriaOperacional:
    def __init__(
        self,
        caminho_log: Path | None = None,
        caminho_central: Path | None = None,
    ) -> None:
        base = caminho_base_execucao()
        self.sessao_id = str(uuid.uuid4())
        self.caminho_log = caminho_log or base / "logs" / "validacao_insert.jsonl"
        central_env = os.environ.get("VALIDACAOINSERT_LOG_CENTRAL", "").strip()
        self.caminho_central = caminho_central or (Path(central_env) if central_env else None)
        self._eventos: list[dict[str, Any]] = []

    def registrar(
        self,
        acao: str,
        detalhes: dict[str, Any] | None = None,
        resumo: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        evento = {
            "timestamp": agora_iso(),
            "sessao_id": self.sessao_id,
            "acao": acao,
            "detalhes": detalhes or {},
            "resumo": resumo or {},
            "metadados": _metadados_app(),
        }
        self._eventos.append(evento)
        self._gravar_jsonl(self.caminho_log, evento)
        if self.caminho_central:
            nome = f"{socket.gethostname()}-{self.sessao_id}.jsonl"
            self._gravar_jsonl(self.caminho_central / nome, evento)
        return evento

    def eventos(self) -> list[dict[str, Any]]:
        return list(self._eventos)

    def exportar_pacote(
        self,
        destino: Path,
        resumo: dict[str, Any],
        sql_entrada: str,
        sql_saida: str,
        arquivos_extras: list[Path] | None = None,
    ) -> None:
        destino.parent.mkdir(parents=True, exist_ok=True)
        payload_resumo = {
            "exportado_em": agora_iso(),
            "sessao_id": self.sessao_id,
            "metadados": _metadados_app(),
            "resumo": resumo,
            "hashes": {
                "entrada_sha256": sha256_texto(sql_entrada) if sql_entrada else "",
                "saida_sha256": sha256_texto(sql_saida) if sql_saida else "",
            },
            "log_local": str(self.caminho_log),
            "log_central": str(self.caminho_central) if self.caminho_central else "",
        }
        eventos = "\n".join(json.dumps(e, ensure_ascii=False, sort_keys=True) for e in self._eventos)
        if eventos:
            eventos += "\n"

        with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED) as pacote:
            pacote.writestr(
                "resumo.json",
                json.dumps(payload_resumo, ensure_ascii=False, indent=2, sort_keys=True),
            )
            pacote.writestr("auditoria.jsonl", eventos)
            pacote.writestr("auditoria-local-tail.jsonl", self._ler_tail_log_local())
            pacote.writestr("sql_entrada.sql", sql_entrada)
            pacote.writestr("sql_saida.sql", sql_saida)
            for extra in arquivos_extras or []:
                if extra.exists() and extra.is_file():
                    pacote.write(extra, arcname=f"extras/{extra.name}")

    def _ler_tail_log_local(self, limite_linhas: int = 200) -> str:
        try:
            linhas = self.caminho_log.read_text(encoding="utf-8").splitlines()
        except OSError:
            return ""
        return "\n".join(linhas[-limite_linhas:]) + ("\n" if linhas else "")

    @staticmethod
    def _gravar_jsonl(caminho: Path, evento: dict[str, Any]) -> None:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with caminho.open("a", encoding="utf-8", newline="\n") as arquivo:
            arquivo.write(json.dumps(evento, ensure_ascii=False, sort_keys=True))
            arquivo.write("\n")
