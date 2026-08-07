from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from .pricing import estimate_cost_usd
from .storage import dashboard_data


def _number(value: int | None) -> str:
    return f"{value or 0:,}".replace(",", ".")


def _month_label(value: str) -> str:
    names = (
        "janeiro", "fevereiro", "março", "abril", "maio", "junho",
        "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
    )
    year, month = value.split("-", 1)
    return f"{names[int(month) - 1]} de {year}"


def _detail_row(row: dict[str, Any]) -> str:
    cost = estimate_cost_usd(
        row["model_resolved"],
        input_cache_write=row["input_cache_write"],
        input_no_cache_write=row["input_no_cache_write"],
        cache_read=row["cache_read"],
        output_tokens=row["output_tokens"],
    )
    cost_attribute = "" if cost is None else f"{cost:.12f}"
    return (
        f'<tr data-month="{escape(row["timestamp"][:7])}" '
        f'data-project="{escape(row["project_id"] or "")}" '
        f'data-model="{escape(row["model_resolved"])}" '
        f'data-decision="{escape(row["decision"])}" '
        f'data-input-write="{row["input_cache_write"]}" '
        f'data-input="{row["input_no_cache_write"]}" '
        f'data-cache="{row["cache_read"]}" data-cost="{cost_attribute}" '
        f'data-output="{row["output_tokens"]}" data-total="{row["total_tokens"]}">'
        f'<td>{escape(row["timestamp"])}</td><td>{escape(row["project_name"] or "Não atribuído")}</td>'
        f'<td>{escape(row["model_resolved"])}</td><td>{_number(row["total_tokens"])}</td>'
        f'<td><span class="badge {escape(row["decision"])}">{escape(row["decision"])}</span></td>'
        f'<td>{escape(row["confidence"])}</td><td>{row["candidate_count"]}</td>'
        f'<td><code>{escape(row["request_id"] or "—")}</code></td></tr>'
    )


def render_dashboard(database: Path, output: Path) -> None:
    data = dashboard_data(database)
    details = data["details"]
    months = sorted({row["timestamp"][:7] for row in details}, reverse=True)
    projects = sorted(
        {(row["project_id"], row["project_name"]) for row in details if row["project_id"]},
        key=lambda item: (item[1] or item[0]).lower(),
    )
    month_options = "".join(
        f'<option value="{escape(month)}">{escape(_month_label(month))}</option>' for month in months
    )
    project_options = "".join(
        f'<option value="{escape(project_id)}">{escape(name or project_id)}</option>'
        for project_id, name in projects
    )
    detail_rows = "".join(_detail_row(row) for row in details)
    html = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cursor Usage Lens</title><style>
:root{{--bg:#0b1020;--panel:#131b31;--text:#edf2ff;--muted:#9babca;--line:#253252;--accent:#7dd3fc;--good:#34d399;--warn:#fbbf24;--bad:#fb7185}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:14px system-ui,sans-serif}}main{{max-width:1240px;margin:auto;padding:40px 24px}}h1{{font-size:32px;margin:0 0 8px}}h2{{margin-bottom:14px}}p,.muted{{color:var(--muted)}}.filters{{display:flex;gap:16px;flex-wrap:wrap;background:var(--panel);border:1px solid var(--line);padding:16px;border-radius:14px;margin:28px 0 14px}}label{{display:grid;gap:6px;color:var(--muted);min-width:210px}}select{{background:#0d1427;color:var(--text);border:1px solid var(--line);padding:10px 12px;border-radius:8px}}.legend{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:14px 0 28px}}.legend-item{{background:rgba(19,27,49,.7);border:1px solid var(--line);border-radius:12px;padding:14px}}.legend-item p{{margin:8px 0 0;line-height:1.45}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:14px;margin:22px 0}}article{{background:var(--panel);padding:18px;border:1px solid var(--line);border-radius:14px}}article span,article small{{display:block;color:var(--muted)}}article strong{{display:block;font-size:26px;margin:6px 0}}section{{margin-top:32px}}.chart-panel{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px}}#usage-chart{{display:block;width:100%;height:auto;min-height:300px}}.chart-legend{{display:flex;gap:18px;flex-wrap:wrap;margin:10px 12px 0;color:var(--muted)}}.chart-key{{display:inline-flex;align-items:center;gap:7px}}.chart-key i{{width:18px;height:4px;border-radius:4px}}.two{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}.table{{overflow:auto;border:1px solid var(--line);border-radius:14px}}table{{width:100%;border-collapse:collapse;background:var(--panel)}}th,td{{padding:11px 13px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}}th{{color:var(--muted);font-weight:600}}code{{font-size:12px}}.badge{{padding:4px 8px;border-radius:99px;background:#26334e}}.matched{{color:var(--good)}}.ambiguous{{color:var(--warn)}}.unmatched{{color:var(--bad)}}@media(max-width:850px){{.two,.legend{{grid-template-columns:1fr 1fr}}}}@media(max-width:600px){{.two,.legend{{grid-template-columns:1fr}}}}
</style></head><body><main><h1>Cursor Usage Lens</h1><p>Consumo oficial relacionado aos projetos locais, com incerteza explícita.</p>
<div class="filters"><label>Mês<select id="month"><option value="all">Todos os meses</option>{month_options}</select></label><label>Projeto<select id="project"><option value="all">Todos os projetos</option>{project_options}</select></label><label>Decisão<select id="decision"><option value="all">Todas</option><option value="matched">Atribuídos</option><option value="ambiguous">Ambíguos</option><option value="unmatched">Sem candidato</option></select></label></div>
<div class="legend" aria-label="Legenda das decisões"><div class="legend-item"><span class="badge matched">Atribuído</span><p>Há evidência suficiente para relacionar o evento oficial a um request e projeto. Somente estes eventos entram nos totais por projeto.</p></div><div class="legend-item"><span class="badge ambiguous">Ambíguo</span><p>Dois ou mais requests são candidatos plausíveis e não há vantagem suficiente para escolher um deles com segurança.</p></div><div class="legend-item"><span class="badge unmatched">Sem candidato</span><p>Nenhum request local compatível foi encontrado na janela de tempo e nos demais sinais disponíveis.</p></div></div>
<div class="cards"><article><span>Eventos no recorte</span><strong id="events">0</strong><small id="decision-breakdown">—</small></article><article><span>Tokens totais</span><strong id="total">0</strong><small>entrada + saída</small></article><article><span>Tokens de entrada</span><strong id="input-total">0</strong><small id="input-breakdown">inclui cache</small></article><article><span>Tokens de saída</span><strong id="output">0</strong><small>resposta e raciocínio</small></article><article><span>Custo equivalente</span><strong id="cost">US$ 0,00</strong><small id="cost-coverage">0% com tarifa conhecida</small></article></div>
<p class="muted">O custo é uma estimativa pela tarifa pública por token e não representa necessariamente cobrança adicional: eventos “Included” são consumidos dentro da franquia do plano.</p>
<section><h2>Uso acumulado por modelo</h2><p class="muted">Tokens oficiais acumulados por dia no recorte selecionado.</p><div class="chart-panel"><svg id="usage-chart" viewBox="0 0 1100 390" role="img" aria-label="Gráfico de tokens acumulados por modelo"></svg><div class="chart-legend" id="chart-legend"></div></div></section>
<div class="two"><section><h2>Modelos consolidados</h2><div class="table"><table><thead><tr><th>Modelo</th><th>Eventos</th><th>Entrada</th><th>Saída</th><th>Tokens</th><th>Custo estimado</th></tr></thead><tbody id="models"></tbody></table></div></section><section><h2>Projetos consolidados</h2><div class="table"><table><thead><tr><th>Projeto</th><th>Eventos</th><th>Tokens</th></tr></thead><tbody id="projects"></tbody></table></div></section></div>
<section><h2>Auditoria de eventos</h2><p class="muted" id="visible-count"></p><div class="table"><table><thead><tr><th>Data</th><th>Projeto</th><th>Modelo</th><th>Tokens</th><th>Decisão</th><th>Confiança</th><th>Candidatos</th><th>Request</th></tr></thead><tbody id="details">{detail_rows}</tbody></table></div></section>
</main><script>
const fmt=n=>new Intl.NumberFormat('pt-BR').format(n);const rows=[...document.querySelectorAll('#details tr')];
function aggregate(visible,key){{const map=new Map;for(const row of visible){{const name=row.dataset[key]||'Não atribuído';const old=map.get(name)||{{events:0,tokens:0,input:0,output:0,cost:0,pricedTokens:0,label:key==='project'?(row.cells[1].textContent||name):name}};old.events++;old.tokens+=+row.dataset.total;old.input+=+row.dataset.input+(+row.dataset.inputWrite)+(+row.dataset.cache);old.output+=+row.dataset.output;if(row.dataset.cost!==''){{old.cost+=+row.dataset.cost;old.pricedTokens+=+row.dataset.total}}map.set(name,old)}}return [...map.values()].sort((a,b)=>b.tokens-a.tokens)}}
const chartColors=['#4ade80','#93c5fd','#60a5fa','#d8a7cf','#fbbf24','#c084fc','#fb7185','#2dd4bf'];const svgNS='http://www.w3.org/2000/svg';function svgEl(name,attrs={{}}){{const node=document.createElementNS(svgNS,name);for(const [key,value] of Object.entries(attrs))node.setAttribute(key,value);return node}}function shortTokens(n){{return n>=1e9?(n/1e9).toFixed(1)+'B':n>=1e6?(n/1e6).toFixed(0)+'M':n>=1e3?(n/1e3).toFixed(0)+'K':String(n)}}
function renderChart(visible){{const svg=document.querySelector('#usage-chart'),legend=document.querySelector('#chart-legend');svg.replaceChildren();legend.replaceChildren();if(!visible.length){{const text=svgEl('text',{{x:550,y:190,fill:'#9babca','text-anchor':'middle'}});text.textContent='Sem dados para o recorte';svg.append(text);return}}const dates=[...new Set(visible.map(r=>r.cells[0].textContent.slice(0,10)))].sort(),models=aggregate(visible,'model').map(x=>x.label),daily=new Map;for(const date of dates)daily.set(date,new Map);for(const row of visible){{const date=row.cells[0].textContent.slice(0,10),model=row.dataset.model;daily.get(date).set(model,(daily.get(date).get(model)||0)+(+row.dataset.total))}}const series=models.map(model=>{{let cumulative=0;return{{model,values:dates.map(date=>cumulative+=daily.get(date).get(model)||0)}}}}),max=Math.max(...series.flatMap(s=>s.values),1),left=78,right=25,top=20,bottom=62,width=1100,height=390,plotW=width-left-right,plotH=height-top-bottom,x=i=>left+(dates.length===1?plotW/2:i*plotW/(dates.length-1)),y=value=>top+plotH-(value/max)*plotH;for(let tick=0;tick<=4;tick++){{const value=max*tick/4,yy=y(value),line=svgEl('line',{{x1:left,y1:yy,x2:width-right,y2:yy,stroke:'#253252','stroke-width':1}}),label=svgEl('text',{{x:left-12,y:yy+4,fill:'#9babca','text-anchor':'end','font-size':12}});label.textContent=shortTokens(value);svg.append(line,label)}}const step=Math.max(1,Math.ceil(dates.length/7));dates.forEach((date,index)=>{{if(index%step&&index!==dates.length-1)return;const label=svgEl('text',{{x:x(index),y:height-25,fill:'#9babca','text-anchor':'middle','font-size':12}});label.textContent=date.slice(5).split('-').reverse().join('/');svg.append(label)}});[...series].reverse().forEach((item,reverseIndex)=>{{const index=series.length-1-reverseIndex,color=chartColors[index%chartColors.length],points=item.values.map((value,i)=>`${{x(i)}},${{y(value)}}`).join(' '),areaPoints=item.values.map((value,i)=>`${{x(i)}} ${{y(value)}}`).join(' L '),area=svgEl('path',{{d:`M ${{x(0)}} ${{top+plotH}} L ${{areaPoints}} L ${{x(dates.length-1)}} ${{top+plotH}} Z`,fill:color,'fill-opacity':.22,stroke:'none'}}),line=svgEl('polyline',{{points,fill:'none',stroke:color,'stroke-width':3,'stroke-linejoin':'round'}}),title=svgEl('title');title.textContent=`${{item.model}}: ${{fmt(item.values.at(-1))}} tokens`;line.append(title);svg.append(area,line)}});series.forEach((item,index)=>{{const key=document.createElement('span');key.className='chart-key';const swatch=document.createElement('i');swatch.style.background=chartColors[index%chartColors.length];key.append(swatch,document.createTextNode(`${{item.model}} · ${{fmt(item.values.at(-1))}}`));legend.append(key)}})}}
function render(){{const month=document.querySelector('#month').value,project=document.querySelector('#project').value,decision=document.querySelector('#decision').value;const visible=rows.filter(r=>(month==='all'||r.dataset.month===month)&&(project==='all'||r.dataset.project===project)&&(decision==='all'||r.dataset.decision===decision));for(const r of rows)r.hidden=!visible.includes(r);const sum=k=>visible.reduce((n,r)=>n+(+r.dataset[k]||0),0);const counts={{matched:0,ambiguous:0,unmatched:0}};for(const r of visible)counts[r.dataset.decision]++;const total=sum('total'),input=sum('input')+sum('inputWrite')+sum('cache'),output=sum('output'),priced=visible.filter(r=>r.dataset.cost!==''),pricedTokens=priced.reduce((n,r)=>n+(+r.dataset.total),0),cost=priced.reduce((n,r)=>n+(+r.dataset.cost),0);document.querySelector('#events').textContent=fmt(visible.length);document.querySelector('#decision-breakdown').textContent=`${{counts.matched}} atribuídos · ${{counts.ambiguous}} ambíguos · ${{counts.unmatched}} sem candidato`;document.querySelector('#total').textContent=fmt(total);document.querySelector('#input-total').textContent=fmt(input);document.querySelector('#input-breakdown').textContent=`${{fmt(sum('input'))}} direto · ${{fmt(sum('inputWrite'))}} escrita · ${{fmt(sum('cache'))}} cache`;document.querySelector('#output').textContent=fmt(output);document.querySelector('#cost').textContent=cost.toLocaleString('pt-BR',{{style:'currency',currency:'USD'}});document.querySelector('#cost-coverage').textContent=`${{total?((pricedTokens/total)*100).toFixed(1):'0.0'}}% dos tokens com tarifa conhecida`;document.querySelector('#models').innerHTML=aggregate(visible,'model').map(x=>`<tr><td>${{x.label}}</td><td>${{x.events}}</td><td>${{fmt(x.input)}}</td><td>${{fmt(x.output)}}</td><td>${{fmt(x.tokens)}}</td><td>${{x.pricedTokens?x.cost.toLocaleString('pt-BR',{{style:'currency',currency:'USD'}}):'—'}}</td></tr>`).join('')||'<tr><td colspan="6">Sem dados</td></tr>';document.querySelector('#projects').innerHTML=aggregate(visible,'project').map(x=>`<tr><td>${{x.label}}</td><td>${{x.events}}</td><td>${{fmt(x.tokens)}}</td></tr>`).join('')||'<tr><td colspan="3">Sem dados</td></tr>';document.querySelector('#visible-count').textContent=`${{visible.length}} de ${{rows.length}} eventos exibidos`;renderChart(visible);}}
for(const id of ['month','project','decision'])document.querySelector('#'+id).addEventListener('change',render);render();
</script></body></html>"""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
