from __future__ import annotations

from dataclasses import dataclass

from .auditoria import sha256_texto
from .models import DeclaracaoInsert
from .sql_formatador import eh_numero_sql


@dataclass(frozen=True)
class AlertaSql:
    nivel: str
    mensagem: str


class InsertService:
    def gerar_sql(self, declaracao: DeclaracaoInsert) -> str:
        declaracao.validar_para_geracao()
        if declaracao.quantidade_inserts_origem > 1:
            return declaracao.para_sql_multiplos()
        return declaracao.para_sql()

    def valores_sql_cru(self, declaracao: DeclaracaoInsert | None) -> list[str]:
        if not declaracao:
            return []
        valores: list[str] = []
        campos = declaracao.nomes_campos()
        for linha_idx, linha in enumerate(declaracao.linhas):
            for campo_idx, valor in enumerate(linha):
                texto = valor.strip()
                if (
                    not texto
                    or texto.upper() == "NULL"
                    or texto.startswith("'")
                    or texto.startswith('"')
                    or eh_numero_sql(texto)
                ):
                    continue
                campo = campos[campo_idx] if campo_idx < len(campos) else f"col_extra_{campo_idx + 1}"
                valores.append(f"linha {linha_idx}, {campo}: {texto}")
        return valores

    def alertas(self, declaracao: DeclaracaoInsert | None) -> list[AlertaSql]:
        if not declaracao:
            return [AlertaSql("info", "Nenhum INSERT carregado")]
        problemas = declaracao.indices_linhas_com_quantidade_invalida()
        if problemas:
            return [
                AlertaSql(
                    "erro",
                    f"{len(problemas)} linha(s) com quantidade de valores divergente",
                )
            ]
        valores_crus = self.valores_sql_cru(declaracao)
        if valores_crus:
            return [
                AlertaSql(
                    "aviso",
                    f"{len(valores_crus)} valor(es) SQL cru/função detectado(s)",
                )
            ]
        return [AlertaSql("ok", "Sem divergências detectadas")]

    def resumo_operacional(
        self,
        declaracao: DeclaracaoInsert | None,
        alteracoes: list[str],
        sql_entrada_hash: str,
        sql_saida: str = "",
    ) -> dict:
        base = {
            "alteracoes": list(alteracoes),
            "sql_entrada_sha256": sql_entrada_hash,
            "sql_saida_sha256": sha256_texto(sql_saida) if sql_saida else "",
        }
        if not declaracao:
            return {"tem_insert": False, **base}

        valores_crus = self.valores_sql_cru(declaracao)
        problemas = declaracao.indices_linhas_com_quantidade_invalida()
        return {
            "tem_insert": True,
            "comando": declaracao.tipo_comando,
            "tabela": declaracao.tabela,
            "statements_origem": declaracao.quantidade_inserts_origem,
            "linhas": len(declaracao.linhas),
            "colunas": len(declaracao.nomes_campos()),
            "linhas_invalidas": problemas,
            "valores_sql_cru_total": len(valores_crus),
            "valores_sql_cru_amostra": valores_crus[:10],
            **base,
        }
