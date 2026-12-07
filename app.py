import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading, queue, time, datetime as dt, webbrowser, sys
from pathlib import Path
from audit import *

BASE=Path(__file__).resolve().parent
DATA=BASE/'dados'; DATA.mkdir(exist_ok=True)
ALL='Todas as turmas'

class BrowserWorker(threading.Thread):
    def __init__(self,store,events):
        super().__init__(daemon=True); self.store=store; self.events=events; self.commands=queue.Queue(); self.stop=threading.Event(); self.page=None; self.browser=None; self.pw=None
    def emit(self,*args): self.events.put(args)
    def close_browser(self):
        if self.browser:
            try: self.browser.close()
            except Exception: pass
        if self.pw:
            try: self.pw.stop()
            except Exception: pass
        self.page=self.browser=self.pw=None
    def open_login(self):
        from playwright.sync_api import sync_playwright
        self.close_browser(); self.pw=sync_playwright().start()
        self.browser=self.pw.chromium.launch(channel='chrome',headless=False,args=['--start-maximized'])
        self.page=self.browser.new_context(no_viewport=True).new_page(); self.page.set_default_timeout(20000)
        self.page.goto(LOGIN,wait_until='domcontentloaded'); self.emit('connection','Chrome aberto: faça o login manualmente. Depois clique Testar conexão.');
    def target(self,year):
        if not self.page or self.page.is_closed(): raise ValueError('Abra o login primeiro.')
        res=self.page.goto(TARGET,wait_until='domcontentloaded',timeout=30000)
        if not res or not res.ok or self.page.url.split('?')[0].lower()!=TARGET.lower(): raise ValueError('Página de consulta indisponível. Confira login e módulo.')
        self.page.locator('#txtMatricula').wait_for(state='visible',timeout=10000)
        actual=page_year(self.page.content())
        if actual!=year: raise ValueError(f'Ano letivo GEMUL: {actual or "não identificado"}; lista: {year}. Confira o contexto.')
    def lookup(self,r):
        self.target(r['year'])
        box=self.page.locator('#txtMatricula')
        # HTML supplied shows onchange="submit()". Fresh navigation prevents stale student ID.
        with self.page.expect_navigation(wait_until='domcontentloaded',timeout=25000) as nav:
            box.fill(r['mat']); box.press('Tab')
        response=nav.value
        if not response or not response.ok or self.page.url.split('?')[0].lower()!=TARGET.lower(): raise ValueError('Consulta não retornou a página esperada.')
        source=self.page.content()
        if page_year(source)!=r['year']: raise ValueError('Ano letivo alterado durante a consulta.')
        return parse_history(source,r['mat'],r['name'])
    def run(self):
        while True:
            cmd,*args=self.commands.get()
            try:
                if cmd=='quit': self.close_browser(); return
                if cmd=='login': self.open_login()
                elif cmd=='test': self.target(args[0]); self.emit('connection','Conexão validada: página e ano letivo reconhecidos.')
                elif cmd=='batch':
                    rows=args[0]; total=len(rows); processed=0; failures=0
                    # Preflight only when a student requires consultation.
                    if any(r['grade'] and r['grade']>1 for r in rows): self.target(rows[0]['year'])
                    for r in rows:
                        if self.stop.is_set(): break
                        try:
                            if r['grade'] is None: raise ValueError('Série atual não reconhecida na coluna Turma.')
                            found=[] if r['grade']==1 else self.lookup(r)
                            status,missing=classify(r['grade'],found)
                            self.store.save(r,status,found,missing,'Regra local; sem consulta necessária.' if status==NA else ''); failures=0
                        except Exception as e:
                            self.store.save(r,ERROR,[],[],str(e).split('\n')[0][:250]); failures+=int(r['grade'] is not None)
                        processed+=1; self.emit('progress',processed,total)
                        if failures>=3:
                            self.emit('connection','Lote interrompido após 3 falhas consecutivas. Confira sessão e retome.'); break
                        if r['grade'] and r['grade']>1: self.stop.wait(0.4)
                    self.emit('complete',processed,total)
            except Exception as e: self.emit('failure',str(e).split('\n')[0][:400])
            finally: self.emit('idle')

class App:
    def __init__(self,root):
        self.root=root; self.store=Store(DATA/'historyaudit.sqlite3'); self.events=queue.Queue(); self.worker=BrowserWorker(self.store,self.events); self.worker.start(); self.busy=False
        root.title('HistoryAudit | Auditoria de Histórico Escolar'); root.geometry('1160x690'); root.minsize(850,520)
        try: root.state('zoomed')
        except tk.TclError: pass
        style=ttk.Style(); style.configure('Treeview',rowheight=27); style.configure('Heading.TLabel',font=('Segoe UI',18,'bold'))
        outer=ttk.Frame(root,padding=14); outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='HistoryAudit',style='Heading.TLabel').pack(anchor='w'); ttk.Label(outer,text='GEMUL • consulta de registros históricos anteriores à série atual • somente leitura').pack(anchor='w',pady=(0,10))
        top=ttk.Frame(outer); top.pack(fill='x'); self.buttons=[]
        def btn(parent,text,action,lock=True):
            b=ttk.Button(parent,text=text,command=action); b.pack(side='left',padx=(0,6));
            if lock: self.buttons.append(b)
            return b
        btn(top,'1. Importar CSV',self.import_csv); btn(top,'2. Abrir login',lambda:self.submit('login')); btn(top,'3. Testar conexão',self.test); btn(top,'4. Testar selecionado',self.test_selected); btn(top,'5. Checar / retomar',self.batch); btn(top,'Rechecar turma',lambda:self.batch(True)); self.stopbutton=btn(top,'Parar',self.stop,False); self.stopbutton.state(['disabled'])
        f=ttk.Frame(outer); f.pack(fill='x',pady=10)
        self.year=tk.StringVar(value=str(dt.date.today().year)); ttk.Label(f,text='Ano letivo da lista:').pack(side='left'); self.yearbox=ttk.Entry(f,textvariable=self.year,width=7); self.yearbox.pack(side='left',padx=5)
        ttk.Label(f,text='Turma:').pack(side='left',padx=(12,3)); self.turma=tk.StringVar(value=ALL); self.combo=ttk.Combobox(f,textvariable=self.turma,state='readonly',width=35); self.combo.pack(side='left'); self.combo.bind('<<ComboboxSelected>>',lambda _:self.refresh())
        ttk.Label(f,text='Exibir:').pack(side='left',padx=(12,3)); self.filter=tk.StringVar(value='Todos'); fc=ttk.Combobox(f,textvariable=self.filter,values=['Todos',REGULAR,DEBT,NA,ERROR,PENDING],state='readonly',width=17); fc.pack(side='left'); fc.bind('<<ComboboxSelected>>',lambda _:self.refresh())
        self.summary=tk.StringVar(); ttk.Label(outer,textvariable=self.summary).pack(anchor='w',pady=(0,6)); self.connection=tk.StringVar(value='Login ainda não aberto.'); ttk.Label(outer,textvariable=self.connection,wraplength=1000).pack(anchor='w')
        grid=ttk.Frame(outer); grid.pack(fill='both',expand=True,pady=8)
        cols=('turma','mat','name','found','missing','status','stamp'); self.tree=ttk.Treeview(grid,columns=cols,show='headings',selectmode='browse')
        for col,label,w in zip(cols,['Turma','Matrícula','Nome do aluno','Encontrados','Ausentes','Situação','Última consulta'],[175,100,270,110,100,145,145]): self.tree.heading(col,text=label); self.tree.column(col,width=w,minwidth=70,stretch=col=='name')
        self.tree.tag_configure(REGULAR,foreground='#16713b'); self.tree.tag_configure(DEBT,foreground='#b42318'); self.tree.tag_configure(ERROR,foreground='#9a6700'); self.tree.tag_configure(NA,foreground='#586374'); self.tree.bind('<<TreeviewSelect>>',self.selection); self.tree.bind('<Double-1>',lambda _:self.copy_mat())
        sy=ttk.Scrollbar(grid,orient='vertical',command=self.tree.yview); sx=ttk.Scrollbar(grid,orient='horizontal',command=self.tree.xview); self.tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set); self.tree.grid(row=0,column=0,sticky='nsew'); sy.grid(row=0,column=1,sticky='ns'); sx.grid(row=1,column=0,sticky='ew'); grid.rowconfigure(0,weight=1); grid.columnconfigure(0,weight=1)
        self.detail=tk.StringVar(value='Selecione um aluno para ver detalhes.'); ttk.Label(outer,textvariable=self.detail,wraplength=1000).pack(anchor='w')
        self.bar=ttk.Progressbar(outer,mode='determinate'); self.bar.pack(fill='x',pady=5); self.progress=tk.StringVar(value='Pronto.'); ttk.Label(outer,textvariable=self.progress).pack(anchor='w')
        bottom=ttk.Frame(outer); bottom.pack(fill='x',pady=(6,0)); btn(bottom,'Copiar matrícula',self.copy_mat,False); btn(bottom,'Imprimir turma / filtro',lambda:self.make_report(False),False); btn(bottom,'Imprimir total / filtro',lambda:self.make_report(True),False); btn(bottom,'Abrir pasta de dados',self.open_data,False)
        existing=self.store.rows(); self.rows=[]
        if existing:self.year.set(str(existing[0]['year']))
        self.refresh(); root.after(150,self.poll); root.protocol('WM_DELETE_WINDOW',self.close)
    def open_data(self):
        import os
        if sys.platform=='win32': os.startfile(DATA)
        else: webbrowser.open(DATA.as_uri())
    def import_csv(self):
        p=filedialog.askopenfilename(initialdir=str(Path(self.store.setting('last_path')).parent) if self.store.setting('last_path') else str(BASE),filetypes=[('CSV UTF-8','*.csv')]);
        if not p:return
        try:
            year=int(self.year.get());
            if not 2000<=year<=2100:raise ValueError('Ano letivo inválido.')
            rows=read_roster(p); unknown=sum(r[3] is None for r in rows)
            if not messagebox.askyesno('Importar',f'{len(rows)} alunos, ano {year}. {unknown} séries não identificadas. Substituir lista ativa? Consultas anteriores serão preservadas.'):return
            self.store.import_rows(rows,year,p); self.turma.set(ALL); self.refresh()
        except Exception as e:messagebox.showerror('Importação',str(e))
    def refresh(self):
        self.rows=self.store.rows(); classes=[ALL]+sorted({r['turma'] for r in self.rows}); self.combo['values']=classes
        if self.turma.get() not in classes:self.turma.set(ALL)
        selected=self.tree.selection(); self.tree.delete(*self.tree.get_children()); scope=self.scope(); counts={s:sum(r['status']==s for r in scope) for s in (REGULAR,DEBT,NA,ERROR,PENDING)}
        self.summary.set(f'Total: {len(scope)} | Regulares: {counts[REGULAR]} | Devedores: {counts[DEBT]} | Sem exigência: {counts[NA]} | Revisar: {counts[ERROR]} | Pendentes: {counts[PENDING]}')
        for r in scope:
            if self.filter.get()!='Todos' and r['status']!=self.filter.get():continue
            self.tree.insert('','end',iid=r['mat'],values=(r['turma'],r['mat'],r['name'],format_years(r['found']),format_years(r['missing']),r['status'],r['stamp']),tags=(r['status'],))
        if selected and self.tree.exists(selected[0]):self.tree.selection_set(selected[0])
    def scope(self):return [r for r in self.rows if self.turma.get()==ALL or r['turma']==self.turma.get()]
    def selected(self):
        sel=self.tree.selection(); return next((r for r in self.rows if sel and r['mat']==sel[0]),None)
    def selection(self,_=None):
        r=self.selected(); self.detail.set(r['detail'] or f"{r['name']} — série atual: {r['grade'] or 'não identificada'}; ano letivo {r['year']}" if r else 'Selecione um aluno.')
    def copy_mat(self):
        r=self.selected()
        if r:self.root.clipboard_clear(); self.root.clipboard_append(r['mat']); self.progress.set('Matrícula copiada.')
    def submit(self,cmd,*args):
        if self.busy:return
        self.busy=True
        for b in self.buttons:b.state(['disabled'])
        if cmd=='batch': self.worker.stop.clear(); self.stopbutton.state(['!disabled']); self.bar['value']=0
        self.worker.commands.put((cmd,*args))
    def test(self):
        try: self.submit('test',self.rows[0]['year'] if self.rows else int(self.year.get()))
        except ValueError:messagebox.showerror('Ano','Informe um ano válido.')
    def test_selected(self):
        r=self.selected()
        if not r:messagebox.showinfo('Teste','Selecione um aluno na tabela.');return
        self.submit('batch',[r])
    def batch(self,recheck=False):
        rows=self.scope(); rows=[r for r in rows if recheck or r['status'] in (PENDING,ERROR)]
        if not rows:messagebox.showinfo('Consulta','Nenhum aluno a processar. Use Rechecar turma para atualizar resultados anteriores.');return
        if messagebox.askyesno('Consulta',f'Consultar {len(rows)} alunos de {self.turma.get()}? A operação é somente leitura.'):self.submit('batch',rows)
    def stop(self):self.worker.stop.set();self.progress.set('Parada solicitada; a consulta atual será concluída.')
    def make_report(self,total):
        rows=self.rows if total else self.scope(); flt=self.filter.get(); rows=[r for r in rows if flt=='Todos' or r['status']==flt]
        if not rows:messagebox.showinfo('Relatório','Nenhum aluno neste filtro.');return
        folder=DATA/'relatorios'; folder.mkdir(exist_ok=True); p=folder/f'relatorio_{dt.datetime.now():%Y%m%d_%H%M%S_%f}.html'; title=f'{ALL if total else self.turma.get()} | {flt} | ano {rows[0]["year"]}'
        report(rows,title,p);webbrowser.open(p.as_uri())
    def poll(self):
        try:
            while True:
                e,*a=self.events.get_nowait()
                if e=='connection':self.connection.set(a[0])
                elif e=='failure':self.connection.set(a[0]);messagebox.showerror('Operação não concluída',a[0])
                elif e=='progress':self.bar['maximum']=a[1];self.bar['value']=a[0];self.progress.set(f'Processados {a[0]} / {a[1]}');self.refresh()
                elif e=='complete':self.progress.set(f'Lote encerrado: {a[0]} / {a[1]} processados. Confira erros e pendências.');self.refresh()
                elif e=='idle':
                    self.busy=False
                    for b in self.buttons:b.state(['!disabled'])
                    self.stopbutton.state(['disabled'])
        except queue.Empty:pass
        self.root.after(150,self.poll)
    def close(self):
        if self.busy: self.stop();messagebox.showinfo('Encerrar','Aguarde a consulta atual finalizar e então feche.');return
        self.worker.commands.put(('quit',)); self.root.destroy()

if __name__=='__main__':
    root=tk.Tk(); App(root); root.mainloop()
