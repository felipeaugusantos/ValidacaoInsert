from app.core.insert_service import InsertService
from app.core.parser_insert import parsear_insert


def test_service_gera_sql_multiplos_statements():
    service = InsertService()
    declaracao = parsear_insert(
        "INSERT INTO clientes (id, nome) VALUES (1, 'Ana');"
        "INSERT INTO clientes (id, nome) VALUES (2, 'Bia');"
    )

    sql = service.gerar_sql(declaracao)

    assert "INSERT INTO clientes (id, nome) VALUES (1, 'Ana');" in sql
    assert "INSERT INTO clientes (id, nome) VALUES (2, 'Bia');" in sql


def test_service_detecta_valor_sql_cru():
    service = InsertService()
    declaracao = parsear_insert("INSERT INTO t (id, criado_em) VALUES (1, NOW());")

    valores = service.valores_sql_cru(declaracao)
    alertas = service.alertas(declaracao)

    assert valores == ["linha 0, criado_em: NOW()"]
    assert alertas[0].nivel == "aviso"


def test_service_resumo_operacional_sem_declaracao():
    service = InsertService()

    resumo = service.resumo_operacional(None, ["acao"], "hash-entrada", "")

    assert resumo["tem_insert"] is False
    assert resumo["alteracoes"] == ["acao"]
    assert resumo["sql_entrada_sha256"] == "hash-entrada"
