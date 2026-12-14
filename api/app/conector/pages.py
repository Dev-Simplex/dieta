"""Telas do conector: entrar e permitir, servidas pela API (HTML simples, sem JavaScript).

Fluxo: o `/authorize` do SDK valida cliente, redirect e PKCE e manda para cá com um `txn`
assinado (o pedido inteiro). Aqui a pessoa entra (ou já está entrada neste navegador) e vê
o consentimento. O Permitir devolve o código ao `redirect_uri` que **já foi validado contra o
registrado**, e que viaja assinado: não existe redirecionamento aberto, e o formulário de
consentimento só existe na resposta a quem provou quem é (é o nosso token anti-CSRF).
"""

from __future__ import annotations

from html import escape
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, Cookie, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ..db import pool, user_conn
from ..ratelimit import bate_no_limite, esquece, quanto_falta
from ..routers.auth import JANELA_LOGIN, LOGIN_POR_CONTA, LOGIN_POR_IP, _client_ip
from ..security import split_refresh_token, verify_password
from .provider import PROVIDER, abre_txn, assina_txn

router = APIRouter(prefix="/oauth", include_in_schema=False)

CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; font-src 'self'; img-src data:; "
    "frame-ancestors 'none'; base-uri 'none'"
)

ESTILO = """
@font-face{font-family:Nunito;font-weight:600;font-display:swap;src:url(/fonts/nunito-600-latin.woff2) format('woff2')}
@font-face{font-family:Nunito;font-weight:800;font-display:swap;src:url(/fonts/nunito-800-latin.woff2) format('woff2')}
:root{--ground:#f4f5f7;--card:#fff;--card2:#f8f9fb;--ink:#1f2430;--ink2:#5b6472;--line:#e8eaee;
--brand:#d8392e;--brand-strong:#b82d23;--over:#dc2626;--carb:#ec4899;--protein:#3b82f6;--fat:#f59e0b}
@media (prefers-color-scheme:dark){:root{--ground:#11141a;--card:#1a1e26;--card2:#20242d;--ink:#eef1f6;
--ink2:#aab2c0;--line:#2a2f3a;--brand:#ff6f63;--brand-strong:#ff8b81;--over:#f87171}}
*{box-sizing:border-box}
body{margin:0;background:var(--ground);color:var(--ink);font:600 15px/1.45 Nunito,'Segoe UI',system-ui,sans-serif}
main{max-width:420px;margin:0 auto;padding:10vh 20px 40px}
.dots{display:flex;gap:8px;margin-bottom:8px}.dots i{width:13px;height:13px;border-radius:999px;display:block}
h1{font-size:30px;font-weight:800;letter-spacing:-.02em;line-height:1.1;margin:0 0 8px}
p{margin:0 0 12px;color:var(--ink2)}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;display:grid;gap:14px}
label{display:grid;gap:6px;font-size:12.5px;font-weight:800;color:var(--ink2)}
input[type=email],input[type=password]{height:46px;border:1px solid var(--line);border-radius:12px;padding:0 12px;
background:var(--card2);color:var(--ink);font:inherit;font-size:16px}
input:focus-visible,button:focus-visible,a:focus-visible{outline:3px solid var(--brand);outline-offset:2px}
.btn{height:50px;border-radius:14px;border:0;background:var(--brand);color:#fff;font:800 15px Nunito,system-ui,sans-serif;
cursor:pointer;width:100%}
.btn:hover{background:var(--brand-strong)}
.quiet{background:var(--card2);color:var(--ink);border:1px solid var(--line)}
.row{display:grid;gap:10px}
.err{color:var(--over);margin:0}
ul{margin:0;padding-left:20px;color:var(--ink)}li{margin:4px 0}
a{color:var(--brand)}small,.small{font-size:13px;color:var(--ink2)}
.who{background:var(--card2);border-radius:12px;padding:10px 12px;color:var(--ink)}
"""


def _pagina(titulo: str, corpo: str, status: int = 200) -> HTMLResponse:
    html = (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(titulo)} · Dieta</title><style>{ESTILO}</style></head><body><main>"
        '<div class="dots" aria-hidden="true"><i style="background:var(--carb)"></i>'
        '<i style="background:var(--protein)"></i><i style="background:var(--fat)"></i></div>'
        f"{corpo}</main></body></html>"
    )
    return HTMLResponse(
        html,
        status_code=status,
        headers={
            "Content-Security-Policy": CSP,
            "X-Frame-Options": "DENY",
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
        },
    )


def _invalida() -> HTMLResponse:
    return _pagina(
        "Pedido expirado",
        "<h1>Esse pedido expirou</h1><p>Volte ao app que pediu o acesso (Claude, ChatGPT) e conecte de novo.</p>",
        400,
    )


def _form_login(txn: str, erro: str | None = None, email: str = "", status: int = 200) -> HTMLResponse:
    msg = f'<p class="err" role="alert">{escape(erro)}</p>' if erro else ""
    return _pagina(
        "Entrar",
        "<h1>Entrar no Dieta</h1><p>Entre para liberar o acesso à sua conta.</p>"
        '<form class="card" method="post" action="/oauth/entrar">'
        f'<input type="hidden" name="txn" value="{escape(txn, quote=True)}">'
        f'<label>E-mail<input type="email" name="email" autocomplete="username" required value="{escape(email, quote=True)}"></label>'
        '<label>Senha<input type="password" name="password" autocomplete="current-password" required></label>'
        f'{msg}<button class="btn" type="submit">Entrar</button>'
        '<p class="small" style="margin:0"><a href="/esqueci" target="_blank" rel="noopener">Esqueci minha senha</a>'
        ' · <a href="/criar-conta" target="_blank" rel="noopener">Criar conta</a></p>'
        '<p class="small" style="margin:0">Entrou com o Google? Abra o Dieta em outra aba, entre por lá e '
        "recarregue esta página.</p></form>",
        status,
    )


def _consentimento(
    txn_token: str, txn: dict, client_name: str, nome: str, email: str, user_id: str
) -> HTMLResponse:
    grant = assina_txn({"txn": txn, "sub": user_id}, "oauth-grant", 10)
    destino = urlparse(txn["redirect_uri"]).hostname or ""
    quem = escape(client_name or "Um aplicativo")
    return _pagina(
        "Permitir acesso",
        f"<h1>{quem} quer acessar sua conta</h1>"
        f"<p>O {quem} vai poder registrar comida, peso e treino na sua conta do Dieta.</p>"
        f'<div class="card"><p class="who" style="margin:0">Conta: <b>{escape(nome)}</b> · {escape(email)}</p>'
        "<ul><li>Ver o saldo do dia e consultar alimentos</li><li>Registrar o que você comeu</li>"
        "<li>Registrar peso e treino</li><li>Salvar produtos que você confirmar</li></ul>"
        '<p class="small" style="margin:0">Ele nunca muda suas metas. Você desliga o acesso quando quiser em '
        f"Ajustes, Agentes. Depois de permitir, você volta para {escape(destino)}.</p>"
        '<form method="post" action="/oauth/permitir" class="row">'
        f'<input type="hidden" name="grant" value="{escape(grant, quote=True)}">'
        '<button class="btn" type="submit" name="decisao" value="permitir">Permitir</button>'
        '<button class="btn quiet" type="submit" name="decisao" value="cancelar">Cancelar</button></form>'
        f'<p class="small" style="margin:0"><a href="/oauth/entrar?txn={escape(txn_token, quote=True)}&amp;outra=1">'
        "Não sou eu, entrar com outra conta</a></p></div>",
    )


async def _cliente_nome(txn: dict) -> str:
    c = await PROVIDER.get_client(txn["client_id"])
    return (c.client_name if c else None) or "Um aplicativo"


async def _sessao_do_navegador(cookie: str | None) -> dict | None:
    """A pessoa já entrou no Dieta neste navegador? Só lê; não renova nem gasta o refresh."""
    parts = split_refresh_token(cookie or "")
    if parts is None:
        return None
    user_id, token_hash = parts
    try:
        async with user_conn(user_id) as conn:
            r = await conn.fetchrow(
                "SELECT u.id, u.name, u.email FROM refresh_tokens t JOIN users u ON u.id = t.user_id"
                " WHERE t.token_hash = $1 AND t.revoked_at IS NULL AND t.expires_at > now()",
                token_hash,
            )
    except Exception:
        return None
    return None if r is None else {"id": str(r["id"]), "name": r["name"], "email": r["email"]}


@router.get("/entrar")
async def entrar(txn: str = "", outra: str = "", dieta_refresh: str | None = Cookie(default=None)):
    dados = abre_txn(txn, "oauth-txn")
    if dados is None:
        return _invalida()
    if not outra:
        sessao = await _sessao_do_navegador(dieta_refresh)
        if sessao:
            return _consentimento(
                txn, dados, await _cliente_nome(dados), sessao["name"], sessao["email"], sessao["id"]
            )
    return _form_login(txn)


@router.post("/entrar")
async def entrar_post(request: Request, txn: str = Form(""), email: str = Form(""), password: str = Form("")):
    dados = abre_txn(txn, "oauth-txn")
    if dados is None:
        return _invalida()
    alvo = email.strip().lower()
    # mesmos contadores do /auth/login: quem erra por aqui gasta o mesmo orçamento
    for chave, limite in (
        (f"login-ip:{_client_ip(request)}", LOGIN_POR_IP),
        (f"login-conta:{alvo}", LOGIN_POR_CONTA),
    ):
        if bate_no_limite(chave, limite, JANELA_LOGIN):
            r = _form_login(txn, "Tentativas demais. Espere alguns minutos e tente de novo.", alvo, 429)
            r.headers["Retry-After"] = str(quanto_falta(chave, JANELA_LOGIN))
            return r
    r = await pool().fetchrow("SELECT * FROM fn_auth_lookup($1)", alvo)
    if r is None or not verify_password(password, r["password_hash"]):
        return _form_login(txn, "E-mail ou senha incorretos.", alvo, 401)
    esquece(f"login-conta:{alvo}")
    return _consentimento(txn, dados, await _cliente_nome(dados), r["name"], r["email"], str(r["id"]))


@router.post("/permitir")
async def permitir(grant: str = Form(""), decisao: str = Form("")):
    g = abre_txn(grant, "oauth-grant")
    if g is None or "txn" not in g or not g.get("sub"):
        return _invalida()
    txn = g["txn"]
    base = txn["redirect_uri"]
    sep = "&" if "?" in base else "?"
    if decisao != "permitir":
        params = {"error": "access_denied", "error_description": "A pessoa não permitiu o acesso"}
    else:
        codigo = await PROVIDER.cria_codigo(txn, g["sub"])
        params = {"code": codigo}
    if txn.get("state"):
        params["state"] = txn["state"]
    # 303: o navegador troca o POST por GET no destino
    return RedirectResponse(
        f"{base}{sep}{urlencode(params)}", status_code=303, headers={"Cache-Control": "no-store"}
    )
