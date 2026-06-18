import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .auditoria import caminho_base_execucao


@dataclass
class ConfiguracoesApp:
    geometria_janela: str = "1280x720+80+40"
    ultima_pasta_sql: str = ""
    ultima_pasta_exportacao: str = ""
    mostrar_painel_lateral: bool = True
    caminho_origem: str = field(default="", repr=False, compare=False)

    @classmethod
    def carregar(cls, caminho: Path | None = None) -> "ConfiguracoesApp":
        caminho = caminho or caminho_padrao_config()
        if not caminho.exists():
            config = cls()
            config.caminho_origem = str(caminho)
            return config
        try:
            dados: dict[str, Any] = json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        persistidos = {"geometria_janela", "ultima_pasta_sql", "ultima_pasta_exportacao", "mostrar_painel_lateral"}
        permitidos = {campo: dados[campo] for campo in persistidos if campo in dados}
        config = cls(**permitidos)
        config.caminho_origem = str(caminho)
        return config

    def salvar(self, caminho: Path | None = None) -> None:
        caminho = caminho or caminho_padrao_config()
        self.caminho_origem = str(caminho)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        dados = asdict(self)
        dados.pop("caminho_origem", None)
        caminho.write_text(
            json.dumps(dados, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )


def caminho_padrao_config() -> Path:
    return caminho_base_execucao() / "config" / "validacao_insert.json"
