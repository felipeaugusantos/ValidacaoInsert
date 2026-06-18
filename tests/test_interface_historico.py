import unittest
import tempfile
from pathlib import Path

import tkinter as tk
from tkinter import ttk
from unittest import mock

from app.core.auditoria import AuditoriaOperacional
from app.core.parser_insert import parsear_insert
from app.ui.main_window import InterfaceInsert
from app.ui.styles import configurar_estilos


class InterfaceHistoricoTest(unittest.TestCase):
    def setUp(self):
        self.raiz = tk.Tk()
        self.raiz.withdraw()
        self.raiz.clipboard_clear()
        estilo = ttk.Style(self.raiz)
        try:
            estilo.theme_use("clam")
        except tk.TclError:
            pass
        configurar_estilos(estilo)
        self.tmpdir = tempfile.TemporaryDirectory()
        self.app = InterfaceInsert(
            self.raiz,
            auditoria=AuditoriaOperacional(caminho_log=Path(self.tmpdir.name) / "auditoria.jsonl"),
        )
        self.app.declaracao = parsear_insert(
            "INSERT INTO clientes (id, nome) VALUES (1, 'Ana'), (2, 'Bia');"
        )
        self.app.atualizar_total_inserts()
        self.app.atualizar_resumo()
        self.app.atualizar_arvore()

    def tearDown(self):
        self.raiz.destroy()
        self.tmpdir.cleanup()

    def test_desfazer_e_refazer_alteracao(self):
        self.app._registrar_estado_para_desfazer()
        self.app.declaracao.linhas[0][1] = "'Clara'"

        self.app.desfazer()
        self.assertEqual("'Ana'", self.app.declaracao.linhas[0][1])

        self.app.refazer()
        self.assertEqual("'Clara'", self.app.declaracao.linhas[0][1])

    def test_novo_processamento_limpa_historico(self):
        self.app._registrar_estado_para_desfazer()
        self.assertTrue(self.app.historico_desfazer)

        self.app._limpar_historico()

        self.assertFalse(self.app.historico_desfazer)
        self.assertFalse(self.app.historico_refazer)

    def test_gerar_insert_bloqueia_linhas_invalidas_e_limpa_saida(self):
        self.app.declaracao = parsear_insert("INSERT INTO clientes (id, nome) VALUES (1);")
        self.app.txt_saida.configure(state="normal")
        self.app.txt_saida.insert("1.0", "SQL ANTIGO")
        self.app.txt_saida.configure(state="disabled")

        with mock.patch("app.ui.main_window.messagebox.showwarning") as aviso:
            self.app.gerar_insert()

        self.assertEqual("", self.app.txt_saida.get("1.0", "end").strip())
        mensagem = aviso.call_args.args[1]
        self.assertIn("Total de linhas problematicas: 1", mensagem)
        self.assertIn("Amostra dos indices: 0", mensagem)
        self.assertIn("SQL nao foi gerado por seguranca", mensagem)

    def test_gerar_insert_bloqueia_sem_linhas_e_limpa_saida(self):
        self.app.declaracao.linhas.clear()
        self.app.txt_saida.configure(state="normal")
        self.app.txt_saida.insert("1.0", "SQL ANTIGO")
        self.app.txt_saida.configure(state="disabled")

        with mock.patch("app.ui.main_window.messagebox.showwarning") as aviso:
            self.app.gerar_insert()

        self.assertEqual("", self.app.txt_saida.get("1.0", "end").strip())
        self.assertIn("Nao ha linhas para gerar SQL", aviso.call_args.args[1])

    def test_resumo_operacional_detecta_sql_cru(self):
        self.app.declaracao.linhas[0][1] = "NOW()"

        resumo = self.app._resumo_operacional("INSERT INTO clientes VALUES (1, NOW());")

        self.assertEqual("clientes", resumo["tabela"])
        self.assertEqual(1, resumo["valores_sql_cru_total"])
        self.assertIn("NOW()", resumo["valores_sql_cru_amostra"][0])

    def test_copiar_saida_exige_confirmacao(self):
        self.app.txt_saida.configure(state="normal")
        self.app.txt_saida.insert("1.0", "INSERT INTO clientes (id, nome) VALUES (1, 'Ana');")
        self.app.txt_saida.configure(state="disabled")

        with mock.patch("app.ui.main_window.confirmar_uso_sql", return_value=False):
            self.app.copiar_saida()

        with self.assertRaises(tk.TclError):
            self.raiz.clipboard_get()

    def test_copiar_saida_confirmado_vai_para_clipboard(self):
        sql = "INSERT INTO clientes (id, nome) VALUES (1, 'Ana');"
        self.app.txt_saida.configure(state="normal")
        self.app.txt_saida.insert("1.0", sql)
        self.app.txt_saida.configure(state="disabled")

        with mock.patch("app.ui.main_window.confirmar_uso_sql", return_value=True):
            self.app.copiar_saida()

        self.assertEqual(sql, self.raiz.clipboard_get())


if __name__ == "__main__":
    unittest.main()
