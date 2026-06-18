from app.core.configuracoes import ConfiguracoesApp


def test_configuracoes_salva_e_carrega(tmp_path):
    caminho = tmp_path / "config.json"
    config = ConfiguracoesApp(
        geometria_janela="900x700+1+2",
        ultima_pasta_sql="C:/sql",
        ultima_pasta_exportacao="C:/export",
        mostrar_painel_lateral=False,
    )

    config.salvar(caminho)
    carregada = ConfiguracoesApp.carregar(caminho)

    assert carregada.geometria_janela == "900x700+1+2"
    assert carregada.ultima_pasta_sql == "C:/sql"
    assert carregada.ultima_pasta_exportacao == "C:/export"
    assert carregada.mostrar_painel_lateral is False


def test_configuracoes_invalidas_voltam_para_padrao(tmp_path):
    caminho = tmp_path / "config.json"
    caminho.write_text("{invalido", encoding="utf-8")

    carregada = ConfiguracoesApp.carregar(caminho)

    assert carregada == ConfiguracoesApp()
