"""Gera os cards de atividade e linguagens do perfil, sem serviço externo.

Uso no GitHub Actions:  GITHUB_TOKEN=... python scripts/gerar_cards.py
Uso com dados salvos:   python scripts/gerar_cards.py dados.json
"""
import json
import os
import sys
import urllib.request
from datetime import date, timedelta
from html import escape
from pathlib import Path

USUARIO = "gustakakkoii"
IGNORAR_REPOS = {"gustakakkoii", "credisim"}
IGNORAR_LINGUAGENS = {"Makefile", "Dockerfile", "Shell"}
AGRUPAR = {"C": "C, Flex e Bison", "Yacc": "C, Flex e Bison", "Lex": "C, Flex e Bison"}
MAX_LINGUAGENS = 5
SAIDA = Path(__file__).resolve().parent.parent / "assets"
MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()

TEMAS = {
    "claro": dict(fundo="#f6f8fa", borda="#d1d9e0", texto="#1f2328", suave="#59636e", trilho="#e1e6eb", cor="#3f7a00"),
    "escuro": dict(fundo="#151b23", borda="#3d444d", texto="#f0f6fc", suave="#9198a1", trilho="#262c36", cor="#8fd14f"),
}


def graphql(consulta, **variaveis):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": consulta, "variables": variaveis}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": USUARIO},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        resposta = json.load(r)
    if resposta.get("errors"):
        raise SystemExit(f"Erro na API do GitHub: {resposta['errors']}")
    return resposta["data"]


def buscar_dados():
    usuario = graphql(
        """query($u:String!){user(login:$u){id contributionsCollection{contributionCalendar{
        weeks{contributionDays{date contributionCount}}}}}}""", u=USUARIO)["user"]
    semanas = usuario["contributionsCollection"]["contributionCalendar"]["weeks"]
    dias = {d["date"]: d["contributionCount"] for s in semanas for d in s["contributionDays"]}
    repos = graphql(
        """query($u:String!,$id:ID!){user(login:$u){repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC){nodes{
        name languages(first:20){edges{size node{name}}}
        defaultBranchRef{target{... on Commit{history(author:{id:$id}){totalCount}}}}}}}}""",
        u=USUARIO, id=usuario["id"])["user"]["repositories"]["nodes"]
    return {"dias": dias, "repos": [
        {"nome": r["name"],
         "commits": r["defaultBranchRef"]["target"]["history"]["totalCount"] if r["defaultBranchRef"] else 0,
         "linguagens": {e["node"]["name"]: e["size"] for e in r["languages"]["edges"]}}
        for r in repos]}


def resumir_dias(dias):
    maior = atual = 0
    semanas = {}
    for iso in sorted(dias):
        d, n = date.fromisoformat(iso), dias[iso]
        atual = atual + 1 if n else 0
        maior = max(maior, atual)
        domingo = d - timedelta(days=(d.weekday() + 1) % 7)
        semanas[domingo] = semanas.get(domingo, 0) + n
    return sum(dias.values()), sum(1 for n in dias.values() if n), maior, sorted(semanas.items())


def resumir_linguagens(repos):
    """Cada commit conta uma vez, dividido pelas linguagens do repositório."""
    pontos = {}
    for r in repos:
        if r["nome"] in IGNORAR_REPOS:
            continue
        ling = {k: v for k, v in r["linguagens"].items() if k not in IGNORAR_LINGUAGENS}
        total = sum(ling.values())
        for nome, tam in ling.items():
            nome = AGRUPAR.get(nome, nome)
            pontos[nome] = pontos.get(nome, 0) + r["commits"] * tam / total
    soma = sum(pontos.values()) or 1
    ordem = sorted(pontos.items(), key=lambda p: -p[1])[:MAX_LINGUAGENS]
    return [(nome, 100 * p / soma) for nome, p in ordem]


def moldura(t, titulo, descricao, corpo):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 740 480" role="img" aria-label="{escape(descricao)}">
<style>text{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif;fill:{t['texto']}}}.s{{fill:{t['suave']}}}</style>
<rect x="1" y="1" width="738" height="478" rx="14" fill="{t['fundo']}" stroke="{t['borda']}" stroke-width="2"/>
<text x="40" y="62" font-size="30" font-weight="600">{titulo}</text>
{corpo}
</svg>
"""


def coluna(x, y, larg, alt, cor):
    r = min(3, alt)
    return (f'<path fill="{cor}" d="M{x:.1f} {y + alt:.1f}V{y + r:.1f}q0 -{r} {r} -{r}h{larg - 2 * r:.1f}'
            f'q{r} 0 {r} {r}V{y + alt:.1f}z"/>')


def card_atividade(t, dias):
    total, ativos, seguidos, semanas = resumir_dias(dias)
    o = []
    for x, valor, rotulo in ((40, total, "contribuições"), (290, ativos, "dias ativos"), (490, f"{seguidos} dia" + "s" * (seguidos != 1), "maior sequência")):
        o.append(f'<text x="{x}" y="140" font-size="60" font-weight="600">{valor}</text>'
                 f'<text class="s" x="{x}" y="176" font-size="26">{rotulo}</text>')
    base, alto, x0, x1 = 410, 170, 40, 700
    passo = (x1 - x0) / len(semanas)
    pico = max(n for _, n in semanas) or 1
    mes_ant, ultimo_x = None, -999
    for i, (dom, n) in enumerate(semanas):
        x = x0 + i * passo
        if n:
            h = max(4, alto * n / pico)
            o.append(coluna(x + 1, base - h, passo - 2.5, h, t["cor"]))
        if dom.month != mes_ant:
            if mes_ant is not None and dom.month % 2 == 0 and x - ultimo_x > 80 and x < x1 - 40:
                o.append(f'<text class="s" x="{x:.1f}" y="446" font-size="24">{MESES[dom.month - 1]}</text>')
                ultimo_x = x
            mes_ant = dom.month
    o.append(f'<path d="M{x0} {base + 1}H{x1}" stroke="{t["borda"]}" stroke-width="2"/>')
    return moldura(t, "Meu último ano no GitHub",
                   f"{total} contribuições no último ano, {ativos} dias ativos, maior sequência de {seguidos} dias", "\n".join(o))


def card_linguagens(t, repos):
    ling = resumir_linguagens(repos)
    o, y = [], 118
    for nome, p in ling:
        o.append(f'<text x="40" y="{y}" font-size="26">{escape(nome)}</text>'
                 f'<text class="s" x="700" y="{y}" font-size="26" text-anchor="end">{p:.0f}%</text>'
                 f'<rect x="40" y="{y + 14}" width="660" height="12" rx="6" fill="{t["trilho"]}"/>'
                 f'<rect x="40" y="{y + 14}" width="{max(12, 6.6 * p):.1f}" height="12" rx="6" fill="{t["cor"]}"/>')
        y += 74
    return moldura(t, "Linguagens por commit",
                   "Linguagens por commit: " + ", ".join(f"{n} {p:.0f}%" for n, p in ling), "\n".join(o))


def main():
    dados = json.loads(Path(sys.argv[1]).read_text()) if len(sys.argv) > 1 else buscar_dados()
    for nome, tema in TEMAS.items():
        (SAIDA / f"atividade-{nome}.svg").write_text(card_atividade(tema, dados["dias"]), encoding="utf-8")
        (SAIDA / f"linguagens-{nome}.svg").write_text(card_linguagens(tema, dados["repos"]), encoding="utf-8")


if __name__ == "__main__":
    main()
