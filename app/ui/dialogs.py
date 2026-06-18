import tkinter as tk
from tkinter import messagebox, ttk


def mostrar_erro(parent, titulo: str, mensagem: str) -> None:
    messagebox.showerror(titulo, mensagem, parent=parent)


def confirmar(parent, titulo: str, mensagem: str) -> bool:
    return messagebox.askyesno(titulo, mensagem, parent=parent)


def confirmar_uso_sql(parent, acao: str, resumo: dict) -> bool:
    janela = tk.Toplevel(parent)
    janela.title("Confirmar uso do SQL gerado")
    janela.transient(parent)
    janela.grab_set()
    janela.resizable(False, False)

    resposta = {"ok": False}

    frame = ttk.Frame(janela, padding=16)
    frame.pack(fill="both", expand=True)

    ttk.Label(frame, text=acao, style="Title.TLabel").grid(
        row=0, column=0, columnspan=2, sticky="w", pady=(0, 10)
    )

    linhas = [
        ("Comando", resumo.get("comando", "-")),
        ("Tabela", resumo.get("tabela", "-")),
        ("Linhas", resumo.get("linhas", 0)),
        ("Colunas", resumo.get("colunas", 0)),
        ("Alterações", len(resumo.get("alteracoes", []))),
        ("SQL cru/funções", resumo.get("valores_sql_cru_total", 0)),
    ]

    for idx, (rotulo, valor) in enumerate(linhas, start=1):
        ttk.Label(frame, text=f"{rotulo}:", style="Muted.TLabel").grid(
            row=idx, column=0, sticky="w", pady=2
        )
        ttk.Label(frame, text=str(valor), style="Panel.TLabel").grid(
            row=idx, column=1, sticky="w", padx=(10, 0), pady=2
        )

    aviso = (
        "Revise o SQL gerado antes de executar em produção. "
        "Valores SQL crus/funções não recebem aspas automaticamente."
    )
    ttk.Label(frame, text=aviso, style="Alert.TLabel", wraplength=420).grid(
        row=len(linhas) + 1, column=0, columnspan=2, sticky="w", pady=(12, 10)
    )

    botoes = ttk.Frame(frame)
    botoes.grid(row=len(linhas) + 2, column=0, columnspan=2, sticky="e")

    def cancelar():
        resposta["ok"] = False
        janela.destroy()

    def confirmar_ok():
        resposta["ok"] = True
        janela.destroy()

    ttk.Button(botoes, text="Cancelar", command=cancelar).pack(side="left", padx=(0, 8))
    ttk.Button(botoes, text="Continuar", style="Primario.TButton", command=confirmar_ok).pack(side="left")

    janela.bind("<Escape>", lambda _e: cancelar())
    janela.bind("<Return>", lambda _e: confirmar_ok())
    janela.update_idletasks()
    w, h = janela.winfo_width(), janela.winfo_height()
    x = parent.winfo_x() + (parent.winfo_width() - w) // 2
    y = parent.winfo_y() + (parent.winfo_height() - h) // 2
    janela.geometry(f"+{x}+{y}")
    janela.wait_window()
    return resposta["ok"]
