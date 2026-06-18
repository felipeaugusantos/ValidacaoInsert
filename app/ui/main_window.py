import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import copy
import threading
import sys
from datetime import datetime
from pathlib import Path

from app.core.auditoria import AuditoriaOperacional, caminho_base_execucao, sha256_arquivo, sha256_texto
from app.core.configuracoes import ConfiguracoesApp
from app.core.exceptions import LinhasInvalidasError
from app.core.insert_service import InsertService
from app.core.models import DeclaracaoInsert
from app.core.parser_insert import parsear_insert
from app.core.sql_formatador import eh_numero_sql, normalizar_valor_editado
from app.version import APP_AUTHOR, APP_BUILD, APP_NAME, APP_RELEASE_DATE, APP_VERSION
from app.ui.dialogs import confirmar_uso_sql
from app.ui.styles import (
    COR_FUNDO,
    COR_LINHA_IMPAR,
    COR_LINHA_PAR,
    COR_NULO,
    COR_PAINEL,
    COR_SELECAO,
    COR_TEXTO,
    FONTE_MONO,
    configurar_estilos,
)

_MAX_LINHAS_EXIBICAO = 200  # máx. de linhas SQL exibidas na Treeview
_MAX_HISTORICO = 30

_MANUAL = (
    "MANUAL — AJUSTE DE INSERT\n\n"
    "1) Inserir o SQL de entrada\n"
    "   • Cole um ou mais INSERTs/REPLACEs na área 'Entrada' OU\n"
    "     use 'Abrir Arquivo .sql/.txt'.\n\n"
    "2) Processar\n"
    "   • Clique em 'Processar INSERT'.\n"
    "   • O programa detecta automaticamente quantos statements existem\n"
    "     no texto e mostra o total logo abaixo.\n\n"
    "3) Visualizar Campos e Valores\n"
    "   • A lista exibe cada linha do INSERT como uma linha da tabela.\n"
    "   • Cada coluna corresponde a um campo (DDA_AGECOB, DDA_BCOCOM…).\n"
    "   • Use a barra de rolagem horizontal para navegar pelos campos\n"
    "     e a vertical para navegar entre as linhas.\n"
    "   • São exibidas no máximo 200 linhas; o INSERT gerado usa todas.\n\n"
    "4) Pesquisar na lista\n"
    "   • Digite no campo 'Pesquisar (campo ou valor)'.\n"
    "   • A lista filtra as linhas que contenham o texto buscado\n"
    "     em qualquer campo ou no nome da linha ('Ln N').\n"
    "   • Para voltar ao normal, clique em 'Limpar Pesquisa'.\n\n"
    "5) Editar valores\n"
    "   • Dê duplo clique em qualquer linha para abrir o diálogo\n"
    "     'Alterar Valor' pré-selecionando aquela linha.\n"
    "   • Regras ao salvar:\n"
    "       - Se deixar vazio → vira NULL.\n"
    "       - Se não for número e não estiver entre aspas → vira texto com aspas.\n"
    "         Ex.: abc → 'abc'\n"
    "       - Aspas internas são escapadas automaticamente.\n"
    "         Ex.: O'Reilly → 'O''Reilly'\n\n"
    "6) Excluir colunas\n"
    "   • Clique em 'Excluir Coluna(s)' para abrir o diálogo de seleção.\n"
    "   • Escolha um ou mais campos na lista e confirme.\n"
    "   • O campo e os valores correspondentes são removidos de TODAS as linhas.\n\n"
    "7) Excluir uma linha\n"
    "   • Ajuste o seletor 'Linha:' para o número desejado (0 = primeira).\n"
    "   • Clique em 'Excluir Linha'.\n\n"
    "8) Gerar novo INSERT/REPLACE\n"
    "   • Clique em 'Gerar Novo INSERT'.\n"
    "   • A saída SEMPRE é limpa antes de gerar de novo.\n"
    "   • Se o texto original tinha vários statements, a ferramenta gera um\n"
    "     bloco separado para cada linha.\n\n"
    "9) Copiar e executar\n"
    "   • Clique em 'Copiar para Clipboard' e execute o SQL no banco.\n\n"
    "Atalhos\n"
    "   • Ctrl+O: abrir SQL/TXT\n"
    "   • Ctrl+S: salvar SQL gerado\n"
    "   • Ctrl+Enter: processar entrada\n"
    "   • Ctrl+G: gerar novo INSERT/REPLACE\n"
    "   • Ctrl+Z / Ctrl+Y: desfazer/refazer\n"
    "   • F1: abrir manual\n\n"
    "Dica:\n"
    "   • Se precisar inserir funções sem aspas (ex.: NOW()), digite já no formato\n"
    "     correto — a regra de texto coloca aspas se não detectar número."
)

_CAMINHO_ICONE      = Path("assets") / "icone.ico"


def _caminho_recurso(relativo: Path) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / relativo


class InterfaceInsert(ttk.Frame):
    def __init__(
        self,
        mestre,
        auditoria: AuditoriaOperacional | None = None,
        configuracoes: ConfiguracoesApp | None = None,
        servico: InsertService | None = None,
    ):
        super().__init__(mestre, style="App.TFrame")
        self.mestre = mestre
        self.declaracao: DeclaracaoInsert | None = None

        self.var_total_inserts = tk.StringVar(value="Total de INSERTs/REPLACEs detectados: 0")
        self.var_resumo = tk.StringVar(value="Nenhum INSERT carregado")
        self.var_pesquisa = tk.StringVar(value="")
        self.filtro_texto: str = ""
        self.var_linha_excluir = tk.IntVar(value=0)
        self.var_status = tk.StringVar(value="Pronto")
        self.var_metric_comando = tk.StringVar(value="-")
        self.var_metric_tabela = tk.StringVar(value="-")
        self.var_metric_linhas = tk.StringVar(value="0")
        self.var_metric_colunas = tk.StringVar(value="0")
        self.var_metric_alteracoes = tk.StringVar(value="0")
        self.var_alerta_visual = tk.StringVar(value="Nenhum alerta")
        self.var_auditoria_visual = tk.StringVar(value="Auditoria local ativa")

        self._editor_entry: tk.Entry | None = None
        self._editor_iid: str | None = None
        self._editor_field_idx: int | None = None
        self._editor_sql_row_idx: int | None = None

        self.btn_copiar: ttk.Button | None = None
        self.btn_salvar_saida: ttk.Button | None = None
        self.btn_exportar_auditoria: ttk.Button | None = None
        self.btn_desfazer: ttk.Button | None = None
        self.btn_refazer: ttk.Button | None = None
        self.historico_desfazer: list[DeclaracaoInsert] = []
        self.historico_refazer: list[DeclaracaoInsert] = []
        self.auditoria = auditoria or AuditoriaOperacional()
        self.configuracoes = configuracoes or ConfiguracoesApp.carregar()
        self.servico = servico or InsertService()
        self._alteracoes_auditaveis: list[str] = []
        self._sql_entrada_hash: str = ""
        self.lst_historico_visual: tk.Listbox | None = None
        self.lbl_config_visual: ttk.Label | None = None

        self._montar_interface()
        self._criar_menu()
        self.var_pesquisa.trace_add("write", lambda *_: self.aplicar_filtro())
        self._atualizar_painel_visual()
        self._registrar_auditoria("app_iniciado")

    # =========================
    # Menu Ajuda
    # =========================
    def _criar_menu(self):
        barra_menu = tk.Menu(self.mestre)
        menu_ajuda = tk.Menu(barra_menu, tearoff=0)
        menu_ajuda.add_command(label="Sobre", command=self.mostrar_sobre)
        menu_ajuda.add_command(label="Manual", command=self.mostrar_manual)
        barra_menu.add_cascade(label="Ajuda", menu=menu_ajuda)
        self.mestre.config(menu=barra_menu)
        self._registrar_atalhos()

    def _registrar_atalhos(self) -> None:
        self.mestre.bind("<Control-o>", lambda _e: self.abrir_arquivo())
        self.mestre.bind("<Control-s>", lambda _e: self.salvar_saida())
        self.mestre.bind("<Control-Return>", lambda _e: self.processar_insert())
        self.mestre.bind("<Control-g>", lambda _e: self.gerar_insert())
        self.mestre.bind("<Control-z>", lambda _e: self.desfazer())
        self.mestre.bind("<Control-y>", lambda _e: self.refazer())
        self.mestre.bind("<F1>", lambda _e: self.mostrar_manual())

    def mostrar_sobre(self):
        executavel = Path(sys.executable).resolve() if getattr(sys, "frozen", False) else caminho_base_execucao() / "dist" / "AjusteInsert.exe"
        hash_exe = "indisponivel"
        if executavel.exists():
            try:
                hash_exe = sha256_arquivo(executavel)
            except OSError:
                hash_exe = "falha ao calcular"
        messagebox.showinfo("Sobre", (
            f"Nome: {APP_NAME}\n"
            f"Versão: {APP_VERSION}\n"
            f"Build: {APP_BUILD}\n"
            f"Data da release: {APP_RELEASE_DATE}\n"
            f"Autor: {APP_AUTHOR}\n"
            f"SHA256 executável: {hash_exe}\n\n"
            f"Executável: {executavel}\n"
            f"Log local: {self.auditoria.caminho_log}\n"
            f"Log central: {self.auditoria.caminho_central or '-'}\n"
            f"Configuração: {self.configuracoes.caminho_origem or '-'}\n\n"
            "Ferramenta para carregar, validar, ajustar e gerar comandos "
            "INSERT/REPLACE SQL com apoio visual."
        ))

    def mostrar_manual(self):
        janela = tk.Toplevel(self.mestre)
        janela.title("Manual - Ajuste de Insert")
        janela.transient(self.mestre)
        janela.resizable(True, True)

        frame = ttk.Frame(janela, padding=10)
        frame.pack(fill="both", expand=True)

        # scrollbar antes do Text para reservar espaço corretamente
        scroll = ttk.Scrollbar(frame, orient="vertical")
        scroll.pack(side="right", fill="y")

        txt = tk.Text(frame, wrap="word", yscrollcommand=scroll.set)
        txt.pack(side="left", fill="both", expand=True)
        scroll.configure(command=txt.yview)

        txt.insert("1.0", _MANUAL)
        txt.configure(state="disabled")

        ttk.Button(janela, text="Fechar", command=janela.destroy).pack(pady=(0, 10))

        # Centraliza e garante que a janela apareça na frente
        janela.update_idletasks()
        w, h = 760, 540
        x = self.mestre.winfo_x() + (self.mestre.winfo_width() - w) // 2
        y = self.mestre.winfo_y() + (self.mestre.winfo_height() - h) // 2
        janela.geometry(f"{w}x{h}+{x}+{y}")
        janela.lift()
        janela.focus_force()

    # =========================
    # Montagem da interface
    # =========================
    def _criar_metrica(self, mestre, coluna: int, titulo: str, variavel: tk.StringVar) -> None:
        frame = ttk.Frame(mestre, style="Metric.TFrame", padding=(10, 8))
        frame.grid(row=0, column=coluna, sticky="ew", padx=(0 if coluna == 0 else 6, 0))
        ttk.Label(frame, textvariable=variavel, style="MetricValue.TLabel").pack(anchor="w")
        ttk.Label(frame, text=titulo, style="MetricCaption.TLabel").pack(anchor="w", pady=(1, 0))

    def _montar_painel_lateral(self, mestre) -> None:
        corpo = ttk.Frame(mestre, style="Panel.TFrame", padding=10)
        corpo.pack(fill="both", expand=True)

        ttk.Label(corpo, text="Auditoria", style="MetricCaption.TLabel").pack(anchor="w")
        ttk.Label(
            corpo,
            textvariable=self.var_auditoria_visual,
            style="Panel.TLabel",
            wraplength=250,
        ).pack(anchor="w", fill="x", pady=(2, 10))

        ttk.Label(corpo, text="Configuração", style="MetricCaption.TLabel").pack(anchor="w")
        self.lbl_config_visual = ttk.Label(
            corpo,
            text="Preferências locais ativas",
            style="Panel.TLabel",
            wraplength=250,
        )
        self.lbl_config_visual.pack(anchor="w", fill="x", pady=(2, 10))

        ttk.Separator(corpo, orient="horizontal").pack(fill="x", pady=(0, 10))
        ttk.Label(corpo, text="Últimas ações", style="MetricCaption.TLabel").pack(anchor="w")

        frame_lista = ttk.Frame(corpo, style="Panel.TFrame")
        frame_lista.pack(fill="both", expand=True, pady=(4, 8))
        scroll = ttk.Scrollbar(frame_lista, orient="vertical")
        scroll.pack(side="right", fill="y")
        self.lst_historico_visual = tk.Listbox(
            frame_lista,
            height=12,
            width=34,
            yscrollcommand=scroll.set,
            activestyle="none",
            borderwidth=1,
            relief="solid",
        )
        self.lst_historico_visual.pack(side="left", fill="both", expand=True)
        scroll.configure(command=self.lst_historico_visual.yview)

        ttk.Button(
            corpo,
            text="Limpar histórico visual",
            command=self._limpar_historico_visual,
        ).pack(anchor="e")

    def _montar_interface(self):
        self.mestre.title("Ajuste de Insert")
        self.mestre.configure(bg=COR_FUNDO)
        self.pack(fill="both", expand=True, padx=16, pady=14)

        cabecalho = ttk.Frame(self, style="App.TFrame")
        cabecalho.pack(fill="x", pady=(0, 8))
        bloco_titulo = ttk.Frame(cabecalho, style="App.TFrame")
        bloco_titulo.pack(side="left", fill="x", expand=True)
        ttk.Label(bloco_titulo, text="Ajuste de Insert", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            bloco_titulo,
            text="Carregue, valide, edite e gere INSERT/REPLACE com rastreabilidade.",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(1, 0))
        ttk.Label(
            cabecalho,
            textvariable=self.var_total_inserts,
            style="Status.TLabel",
        ).pack(side="right", padx=(12, 0))

        painel_metricas = ttk.Frame(self, style="App.TFrame")
        painel_metricas.pack(fill="x", pady=(0, 10))
        for coluna in range(5):
            painel_metricas.columnconfigure(coluna, weight=1, uniform="metricas")
        self._criar_metrica(painel_metricas, 0, "Comando", self.var_metric_comando)
        self._criar_metrica(painel_metricas, 1, "Tabela", self.var_metric_tabela)
        self._criar_metrica(painel_metricas, 2, "Linhas", self.var_metric_linhas)
        self._criar_metrica(painel_metricas, 3, "Colunas", self.var_metric_colunas)
        self._criar_metrica(painel_metricas, 4, "Alterações", self.var_metric_alteracoes)

        painel_alertas = ttk.Frame(self, style="Panel.TFrame")
        painel_alertas.pack(fill="x", pady=(0, 10), ipady=6)
        ttk.Label(
            painel_alertas,
            textvariable=self.var_alerta_visual,
            style="Alert.TLabel",
            anchor="w",
        ).pack(side="left", fill="x", expand=True, padx=(10, 8))
        ttk.Label(
            painel_alertas,
            textvariable=self.var_auditoria_visual,
            style="Success.TLabel",
            anchor="e",
        ).pack(side="right", padx=(8, 10))

        area_conteudo = ttk.Frame(self, style="App.TFrame")
        area_conteudo.pack(fill="both", expand=True)
        area_principal = ttk.Frame(area_conteudo, style="App.TFrame")
        area_principal.pack(side="left", fill="both", expand=True)
        painel_lateral = ttk.LabelFrame(
            area_conteudo,
            text="Suporte e histórico",
            style="Card.TLabelframe",
        )
        if self.configuracoes.mostrar_painel_lateral:
            painel_lateral.pack(side="right", fill="y", padx=(10, 0))
        self._montar_painel_lateral(painel_lateral)

        # Barra de status — reservada primeiro para garantir espaço no fundo
        ttk.Separator(self, orient="horizontal").pack(side="bottom", fill="x", pady=(4, 0))
        ttk.Label(
            self,
            textvariable=self.var_status,
            anchor="w",
            style="Status.TLabel",
        ).pack(side="bottom", fill="x", padx=4)

        # --- Entrada ---
        quadro_entrada = ttk.LabelFrame(area_principal, text="1. Entrada de INSERT / REPLACE", style="Card.TLabelframe")
        quadro_entrada.pack(fill="x", expand=False, pady=(0, 10))

        frame_ent_txt = ttk.Frame(quadro_entrada, style="Panel.TFrame")
        frame_ent_txt.pack(fill="both", expand=True, padx=8, pady=(8, 6))

        self.txt_entrada = tk.Text(frame_ent_txt, height=6, wrap="none")
        scroll_ent = ttk.Scrollbar(frame_ent_txt, orient="vertical", command=self.txt_entrada.yview)
        scroll_ent_x = ttk.Scrollbar(frame_ent_txt, orient="horizontal", command=self.txt_entrada.xview)
        self.txt_entrada.configure(yscrollcommand=scroll_ent.set, xscrollcommand=scroll_ent_x.set)
        scroll_ent_x.pack(side="bottom", fill="x")
        scroll_ent.pack(side="right", fill="y")
        self.txt_entrada.pack(side="left", fill="both", expand=True)
        self._estilizar_texto(self.txt_entrada)

        quadro_botoes_entrada = ttk.Frame(quadro_entrada, style="Toolbar.TFrame")
        quadro_botoes_entrada.pack(fill="x", padx=8, pady=(0, 8))

        ttk.Button(
            quadro_botoes_entrada, text="Colar", command=self.colar_clipboard
        ).pack(side="left", padx=(0, 8))

        ttk.Button(
            quadro_botoes_entrada, text="Abrir SQL/TXT", command=self.abrir_arquivo
        ).pack(side="left")

        ttk.Button(
            quadro_botoes_entrada,
            text="Processar INSERT",
            command=self.processar_insert,
            style="Primario.TButton",
        ).pack(side="right")

        # --- Edição e pesquisa ---
        quadro_meio = ttk.LabelFrame(area_principal, text="2. Edição e conferência", style="Card.TLabelframe")
        quadro_meio.pack(fill="x", pady=(0, 10))

        barra_edicao = ttk.Frame(quadro_meio, style="Toolbar.TFrame")
        barra_edicao.pack(fill="x", padx=8, pady=(8, 6))

        ttk.Button(
            barra_edicao,
            text="Alterar Valor",
            command=self._abrir_dialogo_alterar,
            style="Secundario.TButton",
        ).pack(side="left", padx=(0, 8))

        ttk.Button(
            barra_edicao,
            text="Excluir Coluna(s)",
            command=self.excluir_colunas_selecionadas,
            style="Perigo.TButton",
        ).pack(side="left", padx=(0, 8))

        quadro_excl_linha = ttk.Frame(barra_edicao, style="Panel.TFrame")
        quadro_excl_linha.pack(side="left")

        ttk.Label(quadro_excl_linha, text="Linha:").pack(side="left")
        self.spn_linha_excluir = ttk.Spinbox(
            quadro_excl_linha,
            from_=0, to=0,
            textvariable=self.var_linha_excluir,
            width=4,
            state="disabled",
        )
        self.spn_linha_excluir.pack(side="left", padx=(2, 4))

        ttk.Button(
            quadro_excl_linha,
            text="Excluir Linha",
            command=self.excluir_linha_atual,
            style="Perigo.TButton",
        ).pack(side="left")

        ttk.Separator(barra_edicao, orient="vertical").pack(
            side="left", fill="y", padx=(10, 6), pady=2
        )
        self.btn_desfazer = ttk.Button(
            barra_edicao,
            text="Desfazer",
            command=self.desfazer,
            state="disabled",
        )
        self.btn_desfazer.pack(side="left", padx=(0, 6))

        self.btn_refazer = ttk.Button(
            barra_edicao,
            text="Refazer",
            command=self.refazer,
            state="disabled",
        )
        self.btn_refazer.pack(side="left", padx=(0, 10))

        ttk.Button(
            barra_edicao,
            text="Gerar Novo INSERT",
            command=self.gerar_insert,
            style="Primario.TButton",
        ).pack(side="right")

        # --- Pesquisa ---
        quadro_pesquisa = ttk.Frame(quadro_meio, style="Toolbar.TFrame")
        quadro_pesquisa.pack(fill="x", padx=8, pady=(0, 8))

        ttk.Label(quadro_pesquisa, text="Pesquisar (campo ou valor):").pack(side="left")
        ttk.Entry(quadro_pesquisa, textvariable=self.var_pesquisa, width=40).pack(
            side="left", padx=6
        )
        ttk.Button(
            quadro_pesquisa, text="Limpar Pesquisa", command=self.limpar_pesquisa
        ).pack(side="left")

        ttk.Label(
            quadro_pesquisa,
            text="ℹ  Duplo clique em uma linha para editar",
            style="Status.TLabel",
        ).pack(side="right", padx=(0, 4))

        # --- PanedWindow: Treeview | Saída (redimensionável) ---
        painel = ttk.PanedWindow(area_principal, orient="vertical")
        painel.pack(fill="both", expand=True)

        # Treeview
        quadro_lista = ttk.LabelFrame(painel, text="3. Campos e valores do INSERT", style="Card.TLabelframe")
        painel.add(quadro_lista, weight=3)

        frame_arvore = ttk.Frame(quadro_lista, style="Panel.TFrame")
        frame_arvore.pack(fill="both", expand=True, padx=8, pady=(6, 0))

        self.arvore = ttk.Treeview(
            frame_arvore,
            columns=("campo", "valor"),
            show="headings",
            selectmode="extended",
        )
        self.arvore.heading("campo", text="Campo")
        self.arvore.heading("valor", text="Valor")
        self.arvore.column("campo", width=220, anchor="w", stretch=False)
        self.arvore.column("valor", width=560, anchor="w", stretch=False)

        self.arvore.tag_configure("par", background=COR_LINHA_PAR)
        self.arvore.tag_configure("impar", background=COR_LINHA_IMPAR)
        self.arvore.tag_configure("tudo_nulo", foreground=COR_NULO)
        self.arvore.tag_configure("problema", background="#fff1f2", foreground="#991b1b")

        self.arvore.bind("<Double-1>", self._ao_duplo_clique)

        barra_y = ttk.Scrollbar(frame_arvore, orient="vertical", command=self.arvore.yview)
        barra_x = ttk.Scrollbar(frame_arvore, orient="horizontal", command=self.arvore.xview)
        self.arvore.configure(yscrollcommand=barra_y.set, xscrollcommand=barra_x.set)

        barra_x.pack(side="bottom", fill="x")
        barra_y.pack(side="right", fill="y")
        self.arvore.pack(side="left", fill="both", expand=True)

        # Saída
        quadro_saida = ttk.LabelFrame(painel, text="4. Saída revisável", style="Card.TLabelframe")
        painel.add(quadro_saida, weight=1)

        quadro_saida_btns = ttk.Frame(quadro_saida, style="Toolbar.TFrame")
        quadro_saida_btns.pack(fill="x", padx=8, pady=(6, 2))

        self.btn_copiar = ttk.Button(
            quadro_saida_btns, text="Copiar para Clipboard", command=self.copiar_saida, style="Secundario.TButton"
        )
        self.btn_copiar.pack(side="left")
        self.btn_salvar_saida = ttk.Button(
            quadro_saida_btns, text="Salvar .sql", command=self.salvar_saida, style="Secundario.TButton"
        )
        self.btn_salvar_saida.pack(side="left", padx=(8, 0))
        self.btn_exportar_auditoria = ttk.Button(
            quadro_saida_btns, text="Exportar auditoria", command=self.exportar_auditoria
        )
        self.btn_exportar_auditoria.pack(side="left", padx=(8, 0))
        ttk.Button(
            quadro_saida_btns, text="Antes / Depois", command=self.mostrar_antes_depois
        ).pack(side="left", padx=(8, 0))

        frame_saida = ttk.Frame(quadro_saida, style="Panel.TFrame")
        frame_saida.pack(fill="both", expand=True, padx=8, pady=(0, 6))

        self.txt_saida = tk.Text(frame_saida, height=8, wrap="none", state="disabled")
        scroll_saida = ttk.Scrollbar(frame_saida, orient="vertical", command=self.txt_saida.yview)
        scroll_saida_x = ttk.Scrollbar(frame_saida, orient="horizontal", command=self.txt_saida.xview)
        self.txt_saida.configure(yscrollcommand=scroll_saida.set, xscrollcommand=scroll_saida_x.set)
        scroll_saida_x.pack(side="bottom", fill="x")
        scroll_saida.pack(side="right", fill="y")
        self.txt_saida.pack(side="left", fill="both", expand=True)
        self._estilizar_texto(self.txt_saida)

    # =========================
    # Colunas dinâmicas da árvore
    # =========================
    def _configurar_colunas_arvore(self, campos: list):
        """Cria uma coluna na Treeview para cada campo SQL."""
        col_ids = ("_ln",) + tuple(f"_c{i}" for i in range(len(campos)))
        self.arvore.configure(columns=col_ids)
        self.arvore.heading("_ln", text="#")
        self.arvore.column("_ln", width=55, anchor="center", stretch=False)
        for i, nome in enumerate(campos):
            cid = f"_c{i}"
            self.arvore.heading(cid, text=nome)
            largura = min(260, max(110, len(nome) * 9 + 28))
            self.arvore.column(cid, width=largura, anchor="w", stretch=False)

    def _autoajustar_colunas_arvore(self) -> None:
        if not self.declaracao:
            return
        campos = self.declaracao.nomes_campos()
        for idx, nome in enumerate(campos):
            cid = f"_c{idx}"
            amostras = [nome]
            for linha in self.declaracao.linhas[:50]:
                if idx < len(linha):
                    amostras.append(linha[idx])
            maior = max((len(str(v)) for v in amostras), default=len(nome))
            largura = min(360, max(110, maior * 8 + 28))
            self.arvore.column(cid, width=largura)

    def _estilizar_texto(self, widget: tk.Text) -> None:
        widget.configure(
            background=COR_PAINEL,
            foreground=COR_TEXTO,
            insertbackground=COR_TEXTO,
            selectbackground=COR_SELECAO,
            selectforeground=COR_TEXTO,
            font=FONTE_MONO,
            relief="solid",
            borderwidth=1,
            padx=8,
            pady=6,
        )

    def _atualizar_spinbox(self, num_linhas: int):
        if num_linhas == 0:
            self.spn_linha_excluir.configure(to=0, state="disabled")
            self.var_linha_excluir.set(0)
        else:
            self.spn_linha_excluir.configure(to=max(0, num_linhas - 1), state="normal")
            if self.var_linha_excluir.get() >= num_linhas:
                self.var_linha_excluir.set(0)

    # =========================
    # Funções utilitárias
    # =========================
    def _atualizar_status(self, mensagem: str) -> None:
        self.var_status.set(mensagem)

    def _resumo_operacional(self, sql_saida: str = "") -> dict:
        return self.servico.resumo_operacional(
            self.declaracao,
            self._alteracoes_auditaveis,
            self._sql_entrada_hash,
            sql_saida,
        )

    def _valores_sql_cru(self) -> list[str]:
        return self.servico.valores_sql_cru(self.declaracao)

    def _registrar_auditoria(self, acao: str, detalhes: dict | None = None) -> None:
        try:
            self.auditoria.registrar(
                acao,
                detalhes=detalhes or {},
                resumo=self._resumo_operacional(self.txt_saida.get("1.0", "end").strip())
                if hasattr(self, "txt_saida")
                else {},
            )
        except Exception as e:
            self._atualizar_status(f"Falha ao gravar auditoria local: {e}")

    def _registrar_alteracao(self, descricao: str) -> None:
        descricao_hora = f"{datetime.now().strftime('%H:%M')} - {descricao}"
        self._alteracoes_auditaveis.append(descricao_hora)
        if len(self._alteracoes_auditaveis) > 200:
            self._alteracoes_auditaveis = self._alteracoes_auditaveis[-200:]
        if self.lst_historico_visual is not None:
            self.lst_historico_visual.insert(0, descricao_hora)
            while self.lst_historico_visual.size() > 50:
                self.lst_historico_visual.delete("end")
        if hasattr(self, "var_metric_alteracoes"):
            self._atualizar_painel_visual()

    def _limpar_historico_visual(self) -> None:
        if self.lst_historico_visual is not None:
            self.lst_historico_visual.delete(0, "end")
        self._atualizar_status("Histórico visual limpo")

    def _arquivos_extras_suporte(self) -> list[Path]:
        base = caminho_base_execucao()
        return [
            base / "release-manifest.json",
            base / "SHA256SUMS.txt",
            base / "releases" / f"v{APP_VERSION}" / "release-manifest.json",
            base / "releases" / f"v{APP_VERSION}" / "SHA256SUMS.txt",
        ]

    def _confirmar_uso_saida(self, acao: str, conteudo: str) -> bool:
        resumo = self._resumo_operacional(conteudo)
        return confirmar_uso_sql(self.mestre, acao, resumo)

    def _atualizar_botoes_historico(self) -> None:
        if self.btn_desfazer:
            self.btn_desfazer.configure(
                state="normal" if self.historico_desfazer else "disabled"
            )
        if self.btn_refazer:
            self.btn_refazer.configure(
                state="normal" if self.historico_refazer else "disabled"
            )

    def _limpar_historico(self) -> None:
        self.historico_desfazer.clear()
        self.historico_refazer.clear()
        self._atualizar_botoes_historico()

    def _registrar_estado_para_desfazer(self) -> None:
        if self.declaracao is None:
            return
        self.historico_desfazer.append(copy.deepcopy(self.declaracao))
        if len(self.historico_desfazer) > _MAX_HISTORICO:
            self.historico_desfazer.pop(0)
        self.historico_refazer.clear()
        self._atualizar_botoes_historico()

    def desfazer(self) -> None:
        if not self.historico_desfazer or self.declaracao is None:
            return
        self.historico_refazer.append(copy.deepcopy(self.declaracao))
        self.declaracao = self.historico_desfazer.pop()
        self.atualizar_total_inserts()
        self.atualizar_resumo()
        self.atualizar_arvore()
        self.limpar_saida()
        self._atualizar_botoes_historico()
        self._atualizar_status("Alteração desfeita")
        self._registrar_alteracao("desfazer")
        self._registrar_auditoria("alteracao_desfeita")

    def refazer(self) -> None:
        if not self.historico_refazer or self.declaracao is None:
            return
        self.historico_desfazer.append(copy.deepcopy(self.declaracao))
        if len(self.historico_desfazer) > _MAX_HISTORICO:
            self.historico_desfazer.pop(0)
        self.declaracao = self.historico_refazer.pop()
        self.atualizar_total_inserts()
        self.atualizar_resumo()
        self.atualizar_arvore()
        self.limpar_saida()
        self._atualizar_botoes_historico()
        self._atualizar_status("Alteração refeita")
        self._registrar_alteracao("refazer")
        self._registrar_auditoria("alteracao_refeita")

    def limpar_saida(self):
        self.txt_saida.configure(state="normal")
        self.txt_saida.delete("1.0", "end")
        self.txt_saida.configure(state="disabled")

    def copiar_saida(self):
        conteudo = self.txt_saida.get("1.0", "end").strip()
        if not conteudo:
            messagebox.showinfo("Info", "Nenhum INSERT gerado para copiar.")
            return
        if not self._confirmar_uso_saida("Copiar para clipboard", conteudo):
            self._registrar_auditoria("copia_cancelada")
            return
        self.mestre.clipboard_clear()
        self.mestre.clipboard_append(conteudo)
        self._registrar_auditoria("sql_copiado", {"saida_sha256": sha256_texto(conteudo)})
        self._atualizar_status("SQL copiado para o clipboard")
        if self.btn_copiar:
            self.btn_copiar.configure(text="✓ Copiado!")
            self.mestre.after(
                1500, lambda: self.btn_copiar.configure(text="Copiar para Clipboard")
            )

    def salvar_saida(self):
        conteudo = self.txt_saida.get("1.0", "end").strip()
        if not conteudo:
            messagebox.showinfo("Info", "Nenhum INSERT gerado para salvar.")
            return
        if not self._confirmar_uso_saida("Salvar arquivo .sql", conteudo):
            self._registrar_auditoria("salvamento_cancelado")
            return
        caminho = filedialog.asksaveasfilename(
            title="Salvar INSERT gerado",
            defaultextension=".sql",
            initialdir=self.configuracoes.ultima_pasta_sql or None,
            filetypes=[
                ("Arquivos SQL", "*.sql"),
                ("Arquivos texto", "*.txt"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if not caminho:
            return
        try:
            with open(caminho, "w", encoding="utf-8", newline="\n") as f:
                f.write(conteudo)
                f.write("\n")
        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao salvar arquivo:\n{e}")
            self._registrar_auditoria("erro_salvar_sql", {"erro": str(e), "caminho": caminho})
            return
        self._registrar_auditoria(
            "sql_salvo",
            {"caminho": caminho, "saida_sha256": sha256_texto(conteudo)},
        )
        self.configuracoes.ultima_pasta_sql = str(Path(caminho).parent)
        self.configuracoes.salvar()
        self._atualizar_painel_visual()
        self._atualizar_status(f"SQL salvo em {caminho}")

    def exportar_auditoria(self):
        sql_entrada = self.txt_entrada.get("1.0", "end").strip()
        sql_saida = self.txt_saida.get("1.0", "end").strip()
        caminho = filedialog.asksaveasfilename(
            title="Exportar auditoria",
            defaultextension=".zip",
            initialdir=self.configuracoes.ultima_pasta_exportacao or self.configuracoes.ultima_pasta_sql or None,
            filetypes=[
                ("Pacote ZIP", "*.zip"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if not caminho:
            return
        try:
            self._registrar_auditoria("exportacao_auditoria_iniciada", {"caminho": caminho})
            self.auditoria.exportar_pacote(
                Path(caminho),
                resumo=self._resumo_operacional(sql_saida),
                sql_entrada=sql_entrada,
                sql_saida=sql_saida,
                arquivos_extras=self._arquivos_extras_suporte(),
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao exportar auditoria:\n{e}")
            self._registrar_auditoria("erro_exportar_auditoria", {"erro": str(e), "caminho": caminho})
            return
        self._registrar_auditoria("auditoria_exportada", {"caminho": caminho})
        self.configuracoes.ultima_pasta_exportacao = str(Path(caminho).parent)
        self.configuracoes.salvar()
        self._atualizar_painel_visual()
        self._atualizar_status(f"Auditoria exportada em {caminho}")

    def mostrar_antes_depois(self):
        sql_entrada = self.txt_entrada.get("1.0", "end").strip()
        sql_saida = self.txt_saida.get("1.0", "end").strip()
        if not sql_entrada and not sql_saida:
            messagebox.showinfo("Info", "Nenhum SQL para comparar.")
            return

        janela = tk.Toplevel(self.mestre)
        janela.title("Antes / Depois")
        janela.transient(self.mestre)
        janela.geometry("1100x620")

        frame = ttk.Frame(janela, padding=10)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(1, weight=1)

        ttk.Label(frame, text="SQL original", style="MetricCaption.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(frame, text="SQL gerado", style="MetricCaption.TLabel").grid(row=0, column=1, sticky="w", padx=(8, 0))

        txt_original = tk.Text(frame, wrap="none")
        txt_gerado = tk.Text(frame, wrap="none")
        txt_original.grid(row=1, column=0, sticky="nsew", pady=(4, 0), padx=(0, 4))
        txt_gerado.grid(row=1, column=1, sticky="nsew", pady=(4, 0), padx=(4, 0))
        self._estilizar_texto(txt_original)
        self._estilizar_texto(txt_gerado)
        txt_original.insert("1.0", sql_entrada)
        txt_gerado.insert("1.0", sql_saida)
        txt_original.configure(state="disabled")
        txt_gerado.configure(state="disabled")

        ttk.Button(janela, text="Fechar", command=janela.destroy).pack(pady=(0, 10))
        janela.lift()
        janela.focus_force()

    def atualizar_total_inserts(self):
        total = self.declaracao.quantidade_inserts_origem if self.declaracao else 0
        self.var_total_inserts.set(f"Total de INSERTs/REPLACEs detectados: {total}")

    def atualizar_resumo(self):
        if not self.declaracao:
            self.var_resumo.set("Nenhum INSERT carregado")
            self._atualizar_painel_visual()
            return
        resumo = self.declaracao.resumo()
        problemas = self.declaracao.indices_linhas_com_quantidade_invalida()
        if problemas:
            amostra = ", ".join(str(i) for i in problemas[:10])
            if len(problemas) > 10:
                amostra += ", ..."
            resumo += f" | Conferir linhas: {amostra}"
        self.var_resumo.set(resumo)
        self._atualizar_painel_visual()

    def _atualizar_painel_visual(self) -> None:
        if not self.declaracao:
            self.var_metric_comando.set("-")
            self.var_metric_tabela.set("-")
            self.var_metric_linhas.set("0")
            self.var_metric_colunas.set("0")
            self.var_metric_alteracoes.set(str(len(self._alteracoes_auditaveis)))
            self.var_alerta_visual.set("Nenhum INSERT carregado")
        else:
            self.var_metric_comando.set(self.declaracao.tipo_comando)
            self.var_metric_tabela.set(self.declaracao.tabela)
            self.var_metric_linhas.set(str(len(self.declaracao.linhas)))
            self.var_metric_colunas.set(str(len(self.declaracao.nomes_campos())))
            self.var_metric_alteracoes.set(str(len(self._alteracoes_auditaveis)))
            alertas = self.servico.alertas(self.declaracao)
            self.var_alerta_visual.set(alertas[0].mensagem if alertas else "Sem divergências detectadas")

        destino_central = self.auditoria.caminho_central
        if destino_central:
            self.var_auditoria_visual.set(f"Auditoria local + central: {destino_central}")
        else:
            self.var_auditoria_visual.set(f"Auditoria local: {self.auditoria.caminho_log}")
        if self.lbl_config_visual is not None:
            self.lbl_config_visual.configure(
                text=(
                    f"Última pasta SQL: {self.configuracoes.ultima_pasta_sql or '-'}\n"
                    f"Última exportação: {self.configuracoes.ultima_pasta_exportacao or '-'}"
                )
            )

    def aplicar_filtro(self):
        self.filtro_texto = self.var_pesquisa.get().strip().lower()
        self.atualizar_arvore()

    def limpar_pesquisa(self):
        self.var_pesquisa.set("")
        self.filtro_texto = ""
        self.atualizar_arvore()

    def salvar_configuracoes_janela(self) -> None:
        try:
            self.configuracoes.geometria_janela = self.mestre.geometry()
            self.configuracoes.salvar()
        except Exception:
            pass

    # =========================
    # Normalização de valores editados
    # =========================
    def _eh_numero_sql(self, texto: str) -> bool:
        return eh_numero_sql(texto)

    def _normalizar_valor_editado(self, bruto: str) -> str:
        return normalizar_valor_editado(bruto)

    # =========================
    # Editor inline
    # =========================
    def _fechar_editor(self, salvar: bool):
        if not self._editor_entry:
            return

        if (salvar
                and self.declaracao is not None
                and self._editor_field_idx is not None
                and self._editor_sql_row_idx is not None):
            bruto = self._editor_entry.get()
            novo_valor = self._normalizar_valor_editado(bruto)

            try:
                self.declaracao.linhas[self._editor_sql_row_idx][self._editor_field_idx] = novo_valor
                self._registrar_alteracao(
                    f"linha {self._editor_sql_row_idx}, coluna {self._editor_field_idx} editada inline"
                )
                self._registrar_auditoria(
                    "valor_editado_inline",
                    {
                        "linha": self._editor_sql_row_idx,
                        "coluna": self._editor_field_idx,
                        "novo_valor": novo_valor,
                    },
                )
            except Exception:
                pass

            vals = list(self.arvore.item(self._editor_iid, "values"))
            val_display_idx = self._editor_field_idx + 1
            if val_display_idx < len(vals):
                vals[val_display_idx] = novo_valor
                self.arvore.item(self._editor_iid, values=vals)

        self._editor_entry.destroy()
        self._editor_entry = None
        self._editor_iid = None
        self._editor_field_idx = None
        self._editor_sql_row_idx = None

    def _ao_duplo_clique(self, evento):
        if not self.declaracao or not self.declaracao.linhas:
            return
        iid = self.arvore.identify_row(evento.y)
        coluna = self.arvore.identify_column(evento.x)
        if not iid or not coluna:
            return
        try:
            idx_linha = int(iid)
            idx_coluna_visual = int(coluna.replace("#", ""))
        except ValueError:
            return

        # A primeira coluna visual e a coluna "Ln"; os campos SQL comecam na #2.
        idx_campo = idx_coluna_visual - 2
        if idx_campo < 0:
            return

        linha = self.declaracao.linhas[idx_linha]
        valor_atual = linha[idx_campo] if idx_campo < len(linha) else ""
        self.arvore.selection_set(iid)
        self._abrir_dialogo_alterar(
            campo_inicial_idx=idx_campo,
            linha_inicial_idx=idx_linha,
            valor_atual=valor_atual,
        )

    # =========================
    # Entrada de dados
    # =========================
    def colar_clipboard(self):
        try:
            texto = self.mestre.clipboard_get()
        except tk.TclError:
            messagebox.showwarning("Atenção", "Clipboard vazio ou inacessível.")
            return
        self.txt_entrada.delete("1.0", "end")
        self.txt_entrada.insert("1.0", texto)
        self._registrar_auditoria(
            "entrada_colada_clipboard",
            {"entrada_sha256": sha256_texto(texto), "caracteres": len(texto)},
        )

    def abrir_arquivo(self):
        caminho = filedialog.askopenfilename(
            title="Selecionar arquivo",
            initialdir=self.configuracoes.ultima_pasta_sql or None,
            filetypes=[
                ("Arquivos SQL", "*.sql"),
                ("Arquivos texto", "*.txt"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if not caminho:
            return
        texto = None
        erros = []
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
            try:
                with open(caminho, "r", encoding=encoding) as f:
                    texto = f.read()
                break
            except UnicodeDecodeError as e:
                erros.append(f"{encoding}: {e}")
            except Exception as e:
                messagebox.showerror("Erro", f"Falha ao ler arquivo:\n{e}")
                return
        if texto is None:
            detalhe = "\n".join(erros[:4])
            messagebox.showerror(
                "Erro",
                "Nao foi possivel ler o arquivo com os encodings suportados "
                "(utf-8-sig, utf-8, cp1252, latin1).\n\n"
                f"Detalhes:\n{detalhe}",
            )
            return
        self.txt_entrada.delete("1.0", "end")
        self.txt_entrada.insert("1.0", texto)
        self.configuracoes.ultima_pasta_sql = str(Path(caminho).parent)
        self.configuracoes.salvar()
        self._atualizar_painel_visual()
        self._registrar_auditoria(
            "arquivo_aberto",
            {"caminho": caminho, "entrada_sha256": sha256_texto(texto), "caracteres": len(texto)},
        )

    def processar_insert(self):
        sql = self.txt_entrada.get("1.0", "end").strip()
        if not sql:
            messagebox.showwarning("Atenção", "Cole ou abra um INSERT/REPLACE primeiro.")
            return

        self._sql_entrada_hash = sha256_texto(sql)
        self._alteracoes_auditaveis.clear()
        self._registrar_auditoria(
            "processamento_iniciado",
            {"entrada_sha256": self._sql_entrada_hash, "caracteres": len(sql)},
        )
        self._atualizar_status("Processando…")
        self.mestre.config(cursor="watch")
        self.mestre.update_idletasks()

        def _tarefa():
            try:
                resultado = parsear_insert(sql)
                erro = None
            except Exception as e:
                resultado = None
                erro = e
            self.mestre.after(0, lambda: self._finalizar_processamento(resultado, erro))

        threading.Thread(target=_tarefa, daemon=True).start()

    def _finalizar_processamento(self, resultado, erro):
        self.mestre.config(cursor="")
        if erro is not None:
            self.declaracao = None
            self._limpar_historico()
            self.atualizar_total_inserts()
            self.atualizar_resumo()
            self._atualizar_status(f"Erro: {erro}")
            self._registrar_auditoria("erro_processamento", {"erro": str(erro)})
            messagebox.showerror("Erro ao processar", str(erro))
            return
        self.declaracao = resultado
        self._limpar_historico()
        self.atualizar_total_inserts()
        self.atualizar_resumo()
        self.atualizar_arvore()
        self.limpar_saida()
        n = self.declaracao.quantidade_inserts_origem
        num_linhas = len(self.declaracao.linhas)
        problemas = self.declaracao.indices_linhas_com_quantidade_invalida()
        self._registrar_auditoria(
            "processamento_concluido",
            {"linhas_invalidas": problemas},
        )
        if problemas:
            self._atualizar_status(
                f"{n} statement(s) carregado(s) — tabela {self.declaracao.tabela} — "
                f"{len(problemas)} linha(s) com quantidade de valores divergente"
            )
            return
        if num_linhas > _MAX_LINHAS_EXIBICAO:
            self._atualizar_status(
                f"{n} statement(s) carregado(s) — tabela {self.declaracao.tabela} — "
                f"exibindo {_MAX_LINHAS_EXIBICAO} de {num_linhas} linha(s) na visualização"
            )
        else:
            self._atualizar_status(
                f"{n} statement(s) carregado(s) — tabela {self.declaracao.tabela}"
            )

    # =========================
    # Atualização da árvore
    # =========================
    def atualizar_arvore(self):
        self._fechar_editor(salvar=True)
        self.arvore.delete(*self.arvore.get_children())

        if not self.declaracao or not self.declaracao.linhas:
            self._configurar_colunas_arvore([])
            self._atualizar_spinbox(0)
            return

        num_linhas = len(self.declaracao.linhas)
        self._atualizar_spinbox(num_linhas)

        if self.declaracao.colunas is not None:
            campos = self.declaracao.colunas
        else:
            max_len = max((len(ln) for ln in self.declaracao.linhas), default=0)
            campos = [f"col_{i+1}" for i in range(max_len)]

        self._configurar_colunas_arvore(campos)
        num_campos = len(campos)
        linhas_problematicas = set(self.declaracao.indices_linhas_com_quantidade_invalida())

        contador = 0
        for i, linha in enumerate(self.declaracao.linhas):
            if i >= _MAX_LINHAS_EXIBICAO:
                break

            if self.filtro_texto:
                alvo = f"ln {i} {' '.join(linha)}".lower()
                if self.filtro_texto not in alvo:
                    continue

            valores = tuple(linha[j] if j < len(linha) else "" for j in range(num_campos))
            tag_cor = "par" if contador % 2 == 0 else "impar"
            tags = [tag_cor]
            if i in linhas_problematicas:
                tags.append("problema")
            if all(v.strip().upper() == "NULL" or v.strip() == "" for v in valores):
                tags.append("tudo_nulo")

            self.arvore.insert("", "end", iid=str(i), values=(f"Ln {i}",) + valores, tags=tags)
            contador += 1
        self._autoajustar_colunas_arvore()

    # =========================
    # Exclusão
    # =========================
    def excluir_colunas_selecionadas(self):
        if not self.declaracao:
            return
        self._fechar_editor(salvar=True)
        if self.declaracao.colunas is not None:
            campos = self.declaracao.colunas
        else:
            max_len = max((len(ln) for ln in self.declaracao.linhas), default=0)
            campos = [f"col_{i+1}" for i in range(max_len)]
        self._abrir_dialogo_excluir_colunas(campos)

    def _abrir_dialogo_excluir_colunas(self, campos):
        janela = tk.Toplevel(self.mestre)
        janela.title("Excluir Coluna(s)")
        janela.transient(self.mestre)
        janela.grab_set()
        janela.resizable(False, True)

        frame = ttk.Frame(janela, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Selecione a(s) coluna(s) a excluir:").pack(anchor="w", pady=(0, 6))

        frame_lista = ttk.Frame(frame)
        frame_lista.pack(fill="both", expand=True)

        scroll_lb = ttk.Scrollbar(frame_lista, orient="vertical")
        scroll_lb.pack(side="right", fill="y")
        lb = tk.Listbox(
            frame_lista, selectmode="extended",
            yscrollcommand=scroll_lb.set, height=15, activestyle="none",
        )
        lb.pack(side="left", fill="both", expand=True)
        scroll_lb.configure(command=lb.yview)

        for nome in campos:
            lb.insert("end", nome)

        ttk.Separator(frame, orient="horizontal").pack(fill="x", pady=10)

        frame_btns = ttk.Frame(frame)
        frame_btns.pack(fill="x")

        def _aplicar():
            indices = list(lb.curselection())
            if not indices:
                messagebox.showinfo("Info", "Selecione ao menos uma coluna.", parent=janela)
                return
            if self.declaracao.colunas is None:
                ok = messagebox.askyesno(
                    "Atenção",
                    "Esse INSERT não tinha lista de colunas explícita.\n"
                    "Excluir colunas pode mudar o significado dos valores no banco.\n\n"
                    "Deseja continuar?",
                    parent=janela,
                )
                if not ok:
                    return
            self._registrar_estado_para_desfazer()
            self.declaracao.remover_colunas_por_indices(indices)
            nomes = [campos[i] for i in indices if 0 <= i < len(campos)]
            self._registrar_alteracao(f"colunas excluidas: {', '.join(nomes)}")
            self._registrar_auditoria(
                "colunas_excluidas",
                {"indices": indices, "colunas": nomes},
            )
            self.atualizar_arvore()
            self.atualizar_resumo()
            self.limpar_saida()
            self._atualizar_status(f"{len(indices)} coluna(s) excluída(s)")
            janela.destroy()

        ttk.Button(frame_btns, text="Cancelar", command=janela.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(frame_btns, text="Excluir", command=_aplicar, style="Perigo.TButton").pack(side="left")

        janela.update_idletasks()
        w, h = 380, 460
        x = self.mestre.winfo_x() + (self.mestre.winfo_width() - w) // 2
        y = self.mestre.winfo_y() + (self.mestre.winfo_height() - h) // 2
        janela.geometry(f"{w}x{h}+{x}+{y}")
        janela.lift()
        janela.focus_force()

    def excluir_linha_atual(self):
        if not self.declaracao or not self.declaracao.linhas:
            return

        self._fechar_editor(salvar=True)

        try:
            idx = int(self.var_linha_excluir.get())
        except (ValueError, tk.TclError):
            idx = 0

        total = len(self.declaracao.linhas)
        if idx < 0 or idx >= total:
            messagebox.showwarning("Atenção", f"Linha {idx} não existe. Total: {total} linha(s).")
            return

        ok = messagebox.askyesno(
            "Confirmar",
            f"Excluir a linha {idx}? ({total} linha(s) no total)",
        )
        if not ok:
            return

        self._registrar_estado_para_desfazer()
        self.declaracao.remover_linha(idx)
        self._registrar_alteracao(f"linha excluida: {idx}")
        self._registrar_auditoria("linha_excluida", {"linha": idx})

        if not self.declaracao.linhas:
            self.atualizar_arvore()
            self.atualizar_resumo()
            self.limpar_saida()
            self._atualizar_status("Todas as linhas foram removidas")
            return

        self.atualizar_arvore()
        self.atualizar_resumo()
        self.limpar_saida()
        self._atualizar_status(f"Linha {idx} excluída")

    # =========================
    # Alteração em lote
    # =========================
    def _abrir_dialogo_alterar(
            self,
            campo_inicial_idx: int | None = None,
            linha_inicial_idx: int | None = None,
            valor_atual: str = ""):
        if not self.declaracao or not self.declaracao.linhas:
            messagebox.showwarning("Atenção", "Nenhum INSERT carregado.")
            return

        if self.declaracao.colunas is not None:
            campos = self.declaracao.colunas
        else:
            max_len = max(len(ln) for ln in self.declaracao.linhas)
            campos = [f"col_{i+1}" for i in range(max_len)]

        num_linhas = len(self.declaracao.linhas)

        janela = tk.Toplevel(self.mestre)
        janela.title("Alterar Valor")
        janela.transient(self.mestre)
        janela.grab_set()
        janela.resizable(False, False)

        frame = ttk.Frame(janela, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)

        # Campo
        ttk.Label(frame, text="Campo:").grid(row=0, column=0, sticky="w", pady=(0, 6))
        var_campo = tk.StringVar()
        cmb_campo = ttk.Combobox(
            frame, textvariable=var_campo, values=campos, width=36, state="readonly"
        )
        cmb_campo.grid(row=0, column=1, columnspan=2, sticky="ew", padx=(10, 0), pady=(0, 6))

        if campos:
            idx_campo_inicial = campo_inicial_idx if campo_inicial_idx is not None else 0
            cmb_campo.current(idx_campo_inicial if 0 <= idx_campo_inicial < len(campos) else 0)

        # Valor atual
        ttk.Label(frame, text="Valor atual:").grid(row=1, column=0, sticky="w", pady=(0, 10))
        var_valor_atual = tk.StringVar(value=valor_atual)
        ent_valor_atual = ttk.Entry(frame, textvariable=var_valor_atual, width=36, state="readonly")
        ent_valor_atual.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(10, 0), pady=(0, 10))

        # Novo valor
        ttk.Label(frame, text="Novo valor:").grid(row=2, column=0, sticky="w", pady=(0, 10))
        var_valor = tk.StringVar(value="''")
        ent_valor = ttk.Entry(frame, textvariable=var_valor, width=36)
        ent_valor.grid(row=2, column=1, columnspan=2, sticky="ew", padx=(10, 0), pady=(0, 10))

        # Separador
        ttk.Separator(frame, orient="horizontal").grid(
            row=3, column=0, columnspan=3, sticky="ew", pady=(0, 10)
        )

        # Escopo
        ttk.Label(frame, text="Aplicar em:").grid(row=4, column=0, sticky="nw", pady=(0, 4))

        var_escopo = tk.StringVar(value="linha" if linha_inicial_idx is not None else "todas")

        ttk.Radiobutton(
            frame, text="Todas as linhas", variable=var_escopo, value="todas"
        ).grid(row=4, column=1, columnspan=2, sticky="w", padx=(10, 0))

        frame_linha_esp = ttk.Frame(frame)
        frame_linha_esp.grid(row=5, column=1, columnspan=2, sticky="w", padx=(10, 0), pady=(4, 14))

        ttk.Radiobutton(
            frame_linha_esp, text="Linha específica:", variable=var_escopo, value="linha"
        ).pack(side="left")

        var_linha_dlg = tk.IntVar(value=linha_inicial_idx or 0)
        ttk.Spinbox(
            frame_linha_esp, from_=0, to=max(0, num_linhas - 1),
            textvariable=var_linha_dlg, width=4,
        ).pack(side="left", padx=(6, 0))

        ttk.Label(
            frame_linha_esp,
            text=f"(0 a {num_linhas - 1})",
            foreground="#888888",
            font=("", 8),
        ).pack(side="left", padx=(4, 0))

        # Pré-seleciona a linha específica se houver seleção na Treeview
        selecionados = self.arvore.selection()
        if selecionados:
            try:
                idx_linha_pre = int(selecionados[0])
                var_escopo.set("linha")
                var_linha_dlg.set(idx_linha_pre)
            except (ValueError, IndexError):
                pass

        def _atualizar_valor_atual_dialogo(*_):
            try:
                idx_linha = int(var_linha_dlg.get())
                idx_campo = campos.index(var_campo.get())
            except (ValueError, tk.TclError):
                var_valor_atual.set("")
                return
            if 0 <= idx_linha < num_linhas:
                linha = self.declaracao.linhas[idx_linha]
                var_valor_atual.set(linha[idx_campo] if idx_campo < len(linha) else "")

        cmb_campo.bind("<<ComboboxSelected>>", _atualizar_valor_atual_dialogo)
        var_linha_dlg.trace_add("write", _atualizar_valor_atual_dialogo)
        _atualizar_valor_atual_dialogo()

        # Separador
        ttk.Separator(frame, orient="horizontal").grid(
            row=6, column=0, columnspan=3, sticky="ew", pady=(0, 10)
        )

        # Botões
        frame_btns = ttk.Frame(frame)
        frame_btns.grid(row=7, column=0, columnspan=3, sticky="e")

        def _aplicar():
            campo_sel = var_campo.get()
            if not campo_sel:
                messagebox.showwarning("Atenção", "Selecione um campo.", parent=janela)
                return

            try:
                field_idx = campos.index(campo_sel)
            except ValueError:
                messagebox.showerror("Erro", "Campo não encontrado.", parent=janela)
                return

            novo_valor = self._normalizar_valor_editado(var_valor.get())
            escopo = var_escopo.get()

            if escopo == "todas":
                ok = messagebox.askyesno(
                    "Confirmar troca",
                    f"Você confirma a troca do valor da coluna {campo_sel} "
                    f"para o valor {novo_valor} em {num_linhas} linha(s)?",
                    parent=janela,
                )
                if not ok:
                    return
                self._registrar_estado_para_desfazer()
                for ln in self.declaracao.linhas:
                    if field_idx < len(ln):
                        ln[field_idx] = novo_valor
                self._registrar_alteracao(
                    f"campo {campo_sel} atualizado em todas as linhas para {novo_valor}"
                )
                self._registrar_auditoria(
                    "valor_alterado_lote",
                    {"campo": campo_sel, "coluna": field_idx, "linhas": num_linhas, "novo_valor": novo_valor},
                )
                self._atualizar_status(
                    f"'{campo_sel}' atualizado em {num_linhas} linha(s) → {novo_valor}"
                )
            else:
                idx_linha = var_linha_dlg.get()
                if idx_linha < 0 or idx_linha >= num_linhas:
                    messagebox.showwarning(
                        "Atenção",
                        f"Linha {idx_linha} não existe. Total: {num_linhas} linha(s).",
                        parent=janela,
                    )
                    return
                ok = messagebox.askyesno(
                    "Confirmar troca",
                    f"Você confirma a troca do valor da coluna {campo_sel} "
                    f"para o valor {novo_valor} na linha {idx_linha}?",
                    parent=janela,
                )
                if not ok:
                    return
                self._registrar_estado_para_desfazer()
                if 0 <= idx_linha < num_linhas:
                    ln = self.declaracao.linhas[idx_linha]
                    if field_idx < len(ln):
                        ln[field_idx] = novo_valor
                self._registrar_alteracao(
                    f"campo {campo_sel} atualizado na linha {idx_linha} para {novo_valor}"
                )
                self._registrar_auditoria(
                    "valor_alterado_linha",
                    {"campo": campo_sel, "coluna": field_idx, "linha": idx_linha, "novo_valor": novo_valor},
                )
                self._atualizar_status(
                    f"'{campo_sel}' atualizado na linha {idx_linha} → {novo_valor}"
                )

            self.atualizar_arvore()
            self.atualizar_resumo()
            self.limpar_saida()
            janela.destroy()

        ttk.Button(frame_btns, text="Cancelar", command=janela.destroy).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(
            frame_btns, text="Aplicar", command=_aplicar, style="Primario.TButton"
        ).pack(side="left")

        # Atalhos e posicionamento
        ent_valor.focus_set()
        janela.bind("<Return>", lambda e: _aplicar())
        janela.bind("<Escape>", lambda e: janela.destroy())

        janela.update_idletasks()
        w = janela.winfo_width()
        h = janela.winfo_height()
        x = self.mestre.winfo_x() + (self.mestre.winfo_width() - w) // 2
        y = self.mestre.winfo_y() + (self.mestre.winfo_height() - h) // 2
        janela.geometry(f"+{x}+{y}")

    # =========================
    # Geração de saída
    # =========================
    def gerar_insert(self):
        if not self.declaracao:
            messagebox.showwarning("Atenção", "Nenhum INSERT/REPLACE carregado.")
            self._registrar_auditoria("geracao_bloqueada", {"motivo": "sem_insert_carregado"})
            return

        self._fechar_editor(salvar=True)
        self.limpar_saida()

        try:
            self.declaracao.validar_para_geracao()
        except LinhasInvalidasError as e:
            messagebox.showwarning(
                "Aviso",
                f"{e}\n\nCorrija o INSERT antes de gerar o SQL.",
            )
            self._atualizar_status("Geracao bloqueada: existem linhas invalidas")
            self._registrar_auditoria("geracao_bloqueada", {"motivo": str(e)})
            return

        saida = self.servico.gerar_sql(self.declaracao)

        self.txt_saida.configure(state="normal")
        self.txt_saida.insert("1.0", saida)
        self.txt_saida.configure(state="disabled")
        self._registrar_auditoria(
            "sql_gerado",
            {"saida_sha256": sha256_texto(saida), "caracteres": len(saida)},
        )
        self._atualizar_status(
            f"INSERT gerado — {len(self.declaracao.linhas)} linha(s), "
            f"{len(self.declaracao.nomes_campos())} coluna(s)"
        )


def iniciar_interface():
    raiz = tk.Tk()
    configuracoes = ConfiguracoesApp.carregar()
    raiz.geometry(configuracoes.geometria_janela)
    caminho_icone = _caminho_recurso(_CAMINHO_ICONE)
    if caminho_icone.exists():
        try:
            raiz.iconbitmap(str(caminho_icone))
        except tk.TclError:
            pass
    estilo = ttk.Style(raiz)
    try:
        estilo.theme_use("clam")
    except Exception:
        pass
    configurar_estilos(estilo)
    app = InterfaceInsert(raiz, configuracoes=configuracoes)
    raiz.minsize(980, 680)
    try:
        raiz.state("zoomed")
    except tk.TclError:
        pass
    def _ao_fechar():
        app.salvar_configuracoes_janela()
        raiz.destroy()

    raiz.protocol("WM_DELETE_WINDOW", _ao_fechar)
    try:
        raiz.mainloop()
    except KeyboardInterrupt:
        app.salvar_configuracoes_janela()
        raiz.destroy()
