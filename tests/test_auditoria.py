import json
import zipfile

from app.core.auditoria import AuditoriaOperacional, sha256_texto


def test_auditoria_grava_jsonl_e_exporta_pacote(tmp_path):
    caminho_log = tmp_path / "logs" / "validacao_insert.jsonl"
    auditoria = AuditoriaOperacional(caminho_log=caminho_log)

    auditoria.registrar("teste", {"ok": True}, {"linhas": 1})

    assert caminho_log.exists()
    linha = caminho_log.read_text(encoding="utf-8").strip()
    evento = json.loads(linha)
    assert evento["acao"] == "teste"
    assert evento["detalhes"] == {"ok": True}
    assert evento["resumo"] == {"linhas": 1}

    destino = tmp_path / "auditoria.zip"
    auditoria.exportar_pacote(
        destino,
        resumo={"linhas": 1},
        sql_entrada="INSERT INTO t (id) VALUES (1);",
        sql_saida="INSERT INTO t (id) VALUES (2);",
    )

    with zipfile.ZipFile(destino) as pacote:
        nomes = set(pacote.namelist())
        assert {"resumo.json", "auditoria.jsonl", "sql_entrada.sql", "sql_saida.sql"} <= nomes
        resumo = json.loads(pacote.read("resumo.json").decode("utf-8"))

    assert resumo["hashes"]["entrada_sha256"] == sha256_texto("INSERT INTO t (id) VALUES (1);")
    assert resumo["hashes"]["saida_sha256"] == sha256_texto("INSERT INTO t (id) VALUES (2);")
