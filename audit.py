"""HistoryAudit: read-only GEMUL school history presence audit."""
import csv, re, sqlite3, unicodedata, html, datetime as dt
from pathlib import Path
from contextlib import contextmanager
from bs4 import BeautifulSoup

LOGIN = 'https://gemul-aparecida.com.br/login/index.asp'
TARGET = 'https://gemul-aparecida.com.br/app/sca_historico_escolar_novoCon.asp'
REGULAR, DEBT, NA, ERROR, PENDING = 'REGULAR', 'DEVEDOR', 'SEM EXIGÊNCIA', 'ERRO / REVISAR', 'PENDENTE'

def norm(s):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD', str(s)) if not unicodedata.combining(c)).upper().split())

def grade_of(s):
    m = re.search(r'(?<!\d)([1-9])\s*[º°ªO.]?\s*ANO\b', norm(s))
    return int(m[1]) if m else None

def read_roster(path):
    raw = Path(path).read_bytes()
    try: content = raw.decode('utf-8-sig')
    except UnicodeDecodeError: raise ValueError('Salve como CSV UTF-8 no Excel.')
    import io
    sample = content[:8192]
    try: dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
    except csv.Error: raise ValueError('Separador CSV não identificado.')
    reader = csv.DictReader(io.StringIO(content), dialect=dialect)
    headers = {norm(k):k for k in (reader.fieldnames or [])}
    required = ['TURMA','MATRICULA','NOME DO ALUNO']
    if not all(k in headers for k in required): raise ValueError('Cabeçalhos exigidos: Turma, Matrícula, Nome do Aluno.')
    rows, seen = [], set()
    for line,r in enumerate(reader,2):
        if not any(str(v or '').strip() for v in r.values()): continue
        turma,mat,name = [(r.get(headers[k]) or '').strip() for k in required]
        if not turma or not name or not re.fullmatch(r'\d{1,10}',mat): raise ValueError(f'Linha {line}: turma, matrícula numérica ou nome inválido.')
        if mat in seen: raise ValueError(f'Linha {line}: matrícula duplicada. Corrija antes de importar.')
        seen.add(mat); rows.append((mat,name,turma,grade_of(turma)))
    if not rows: raise ValueError('Arquivo sem alunos.')
    return rows

def classify(grade, found):
    if grade is None or not 1 <= grade <= 9: return ERROR, []
    missing = sorted(set(range(1,grade))-set(found))
    return (NA if grade==1 else DEBT if missing else REGULAR),missing

def parse_history(source, matrícula, name):
    soup = BeautifulSoup(source,'html.parser')
    def val(id):
        el=soup.select_one('#'+id); return str(el.get('value','')).strip() if el else ''
    if val('txtMatricula') != matrícula or not val('txtCodAluno') or val('txtCodAluno')=='0':
        raise ValueError('Identidade/matrícula não confirmada pelo GEMUL.')
    if not val('txtNomealuno') or norm(val('txtNomealuno')) != norm(name):
        raise ValueError('Nome retornado difere da lista ou está vazio.')
    expected = ['ANO','SEMESTRE','ESCOLA','CURSO','PERIODO/SERIE','ACAO']
    matches=[]
    for table in soup.find_all('table'):
        h=table.select('thead th')
        if [norm(x.get_text(' ',strip=True)) for x in h]==expected: matches.append(table)
    if len(matches)!=1: raise ValueError('Tabela de estudos não encontrada ou ambígua.')
    tbody=matches[0].find('tbody')
    if tbody is None: raise ValueError('Tabela sem corpo reconhecível.')
    found=set()
    for row in tbody.find_all('tr',recursive=False):
        cells=[x.get_text(' ',strip=True) for x in row.find_all('td',recursive=False)]
        if not cells: continue
        if len(cells)==1 and norm(cells[0]) in {'NENHUM REGISTRO ENCONTRADO','NENHUM REGISTRO','NENHUM HISTORICO CADASTRADO','SEM REGISTROS'}: continue
        if len(cells)!=6 or not re.fullmatch(r'\d{4}',cells[0]): raise ValueError('Linha de histórico inesperada; revisão necessária.')
        course=norm(cells[3])
        if course in {'EDUCACAO INFANTIL','ENSINO MEDIO'}: continue
        if 'ENSINO FUNDAMENTAL' not in course or 'EJA' in course: raise ValueError('Curso não reconhecido; revisão necessária.')
        grade=grade_of(cells[4])
        if grade is None: raise ValueError('Série histórica não reconhecida; revisão necessária.')
        found.add(grade)
    return sorted(found)

def page_year(source):
    soup=BeautifulSoup(source,'html.parser')
    m=re.search(r'Ano Letivo:\s*(\d{4})',soup.get_text(' ',strip=True),re.I)
    return int(m[1]) if m else None

class Store:
    def __init__(self,path):
        self.path=path
        with self.conn() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS roster (mat TEXT PRIMARY KEY,name TEXT NOT NULL,turma TEXT NOT NULL,grade INTEGER,year INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS checks (id INTEGER PRIMARY KEY,mat TEXT NOT NULL,name TEXT NOT NULL,grade INTEGER,year INTEGER NOT NULL,status TEXT NOT NULL,found TEXT NOT NULL,missing TEXT NOT NULL,detail TEXT NOT NULL,stamp TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS checks_idx ON checks(mat,year,grade,id);
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY,value TEXT);''')
    @contextmanager
    def conn(self):
        c=sqlite3.connect(self.path,timeout=15); c.row_factory=sqlite3.Row
        try:
            with c: yield c
        finally: c.close()
    def import_rows(self,rows,year,path):
        with self.conn() as c:
            c.execute('DELETE FROM roster'); c.executemany('INSERT INTO roster VALUES (?,?,?,?,?)',[(*r,year) for r in rows]); c.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',('last_path',str(path)))
    def setting(self,k):
        with self.conn() as c:
            r=c.execute('SELECT value FROM settings WHERE key=?',(k,)).fetchone(); return r[0] if r else ''
    def rows(self):
        with self.conn() as c:
            return [dict(x) for x in c.execute('''SELECT r.*, COALESCE(h.status,?) status,COALESCE(h.found,'') found,COALESCE(h.missing,'') missing,COALESCE(h.detail,'') detail,COALESCE(h.stamp,'') stamp FROM roster r LEFT JOIN checks h ON h.id=(SELECT max(id) FROM checks WHERE mat=r.mat AND year=r.year AND grade IS r.grade AND name=r.name) ORDER BY turma,name''',(PENDING,))]
    def save(self,r,status,found,missing,detail=''):
        with self.conn() as c:
            c.execute('INSERT INTO checks(mat,name,grade,year,status,found,missing,detail,stamp) VALUES (?,?,?,?,?,?,?,?,?)',(r['mat'],r['name'],r['grade'],r['year'],status,','.join(map(str,found)),','.join(map(str,missing)),detail,dt.datetime.now().isoformat(timespec='seconds')))

def format_years(s): return ', '.join(f'{x}º' for x in s.split(',') if x) or '—'

def report(rows, title, path):
    esc=lambda x:html.escape(str(x))
    counts={s:sum(r['status']==s for r in rows) for s in (REGULAR,DEBT,NA,ERROR,PENDING)}
    parts=['<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>HistoryAudit</title><style>@page{size:A4 landscape;margin:12mm}body{font:12px Arial;color:#18232f}h1{font-size:22px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #aaa;padding:5px;text-align:left}th{background:#eee}tr{break-inside:avoid}thead{display:table-header-group}h2{break-after:avoid}@media print{button{display:none}}</style><body>',f'<h1>Auditoria de histórico escolar</h1><h2>{esc(title)}</h2><p>Gerado: {dt.datetime.now():%d/%m/%Y %H:%M} | Total listado: {len(rows)} | '+ ' | '.join(f'{esc(k)}: {v}' for k,v in counts.items())+'</p><p>Verificação de presença de séries anteriores; não certifica notas ou carga horária.</p><button onclick="window.print()">Imprimir / salvar PDF</button>']
    from itertools import groupby
    for turma,group in groupby(sorted(rows,key=lambda r:(r['turma'],r['name'])),lambda r:r['turma']):
        parts.append(f'<h2>{esc(turma)}</h2><table><thead><tr><th>Matrícula</th><th>Aluno</th><th>Encontrados</th><th>Ausentes</th><th>Situação</th><th>Consulta</th></tr></thead><tbody>')
        for r in group:
            values=[r['mat'],r['name'],format_years(r['found']),format_years(r['missing']),r['status'],r['stamp'] or 'Não consultado']
            parts.append('<tr>'+''.join(f'<td>{esc(x)}</td>' for x in values)+'</tr>')
        parts.append('</tbody></table>')
    parts.append('</body></html>'); Path(path).write_text('\n'.join(parts),encoding='utf-8')
