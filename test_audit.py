import unittest, tempfile
from pathlib import Path
from audit import *

MAT='123456789'; NAME='ALUNO FICTÍCIO'
def fixture(grades=(),mat=MAT,name=NAME):
    rows=''.join(f'<tr><td>{2020+i}</td><td>Anual</td><td>Escola fictícia</td><td>ENSINO FUNDAMENTAL</td><td>{g}º ANO</td><td></td></tr>' for i,g in enumerate(grades))
    return f'<input id="txtMatricula" value="{mat}"><input id="txtCodAluno" value="42"><input id="txtNomealuno" value="{name}"><table><thead><tr>'+''.join(f'<th>{h}</th>' for h in ['Ano','Semestre','Escola','Curso','Período/Série','Ação'])+f'</tr></thead><tbody>{rows}</tbody></table><footer>Ano Letivo: 2026</footer>'

class AuditTests(unittest.TestCase):
    def test_grade(self):
        for g in range(1,10): self.assertEqual(grade_of(f'EF201MA25 - {g}º ANO A'),g)
        self.assertIsNone(grade_of('PRÉ-ESCOLA'))
    def test_regular(self): self.assertEqual(classify(5,parse_history(fixture([1,2,3,4]),MAT,NAME)),(REGULAR,[]))
    def test_duplicate_and_current(self): self.assertEqual(classify(5,parse_history(fixture([1,1,2,4,5]),MAT,NAME)),(DEBT,[3]))
    def test_first_grade(self): self.assertEqual(classify(1,[]),(NA,[]))
    def test_empty(self): self.assertEqual(classify(3,parse_history(fixture(),MAT,NAME)),(DEBT,[1,2]))
    def test_mismatch(self):
        with self.assertRaises(ValueError):parse_history(fixture([1],mat='999'),MAT,NAME)
        with self.assertRaises(ValueError):parse_history(fixture([1],name='OUTRO'),MAT,NAME)
    def test_wrong_page(self):
        with self.assertRaises(ValueError):parse_history('<html>login</html>',MAT,NAME)
    def test_bad_series(self):
        with self.assertRaises(ValueError):parse_history(fixture([1]).replace('1º ANO','OUTRO'),MAT,NAME)
    def test_year(self): self.assertEqual(page_year(fixture()),2026)
    def test_unknown(self): self.assertEqual(classify(None,[]),(ERROR,[]))
    def test_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'sample.csv'
            for sep in (',',';'):
                p.write_text(sep.join(['Turma','Matrícula','Nome do Aluno'])+'\n'+sep.join(['2º ANO A','000123','Érica'])+'\n',encoding='utf-8-sig')
                self.assertEqual(read_roster(p),[('000123','Érica','2º ANO A',2)])
    def test_storage_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); s=Store(p/'db.sqlite'); roster=[(MAT,NAME,'5º ANO A',5)];s.import_rows(roster,2026,'x.csv'); r=s.rows()[0];self.assertEqual(r['status'],PENDING)
            s.save(r,DEBT,[1,2,4],[3]);s2=Store(p/'db.sqlite'); self.assertEqual(s2.rows()[0]['status'],DEBT)
            s2.import_rows(roster,2026,'x.csv'); self.assertEqual(s2.rows()[0]['missing'],'3')
            report(s2.rows(),'Teste',p/'r.html'); self.assertIn('DEVEDOR',(p/'r.html').read_text())
            s2.import_rows(roster,2027,'x.csv');self.assertEqual(s2.rows()[0]['status'],PENDING)
    def test_no_misclassification_on_unexpected_table(self):
        with self.assertRaises(ValueError):parse_history(fixture([1]).replace('<th>Ano</th>','<th>Outro</th>'),MAT,NAME)
    def test_escape_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);s=Store(p/'db.sqlite');s.import_rows([(MAT,'<script>','2º ANO A',2)],2026,'x');report(s.rows(),'T',p/'r.html');self.assertIn('&lt;script&gt;',(p/'r.html').read_text())
if __name__=='__main__':unittest.main()
