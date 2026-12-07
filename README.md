# HistoryAudit — versão 0.1.0 (piloto)

Auditoria de presença de registros históricos no GEMUL, exclusivamente por consulta. Não inclui, altera ou exclui dados no GEMUL. Não certifica a integridade de notas, disciplinas, aprovação ou carga horária.

## Começar no Windows
1. Extraia o ZIP para uma pasta de sua escolha. É necessário Python 3.10+ com Tkinter e Google Chrome instalado.
2. Exporte a lista original do Excel como **CSV UTF-8 (Delimitado por vírgulas)**. Cabeçalhos: `Turma`, `Matrícula`, `Nome do Aluno`. Vírgula, ponto e vírgula e tabulação são aceitos. Mantenha matrículas como texto, sem notação científica.
3. Execute `INICIAR.bat`. Se dependências ausentes, execute `INSTALAR.bat` e repita. Não é necessário instalar Chromium do Playwright: o programa usa o Chrome instalado. Nenhuma senha é solicitada pelo programa.
4. Informe o ano letivo da lista antes de importar. Clique em **Importar CSV**. Uma nova importação substitui a lista ativa, mas não apaga as consultas anteriores; resultados só são reaproveitados para a mesma matrícula, nome, série e ano letivo. Não importe listas de anos diferentes juntas.
5. Clique **Abrir login**, autentique manualmente na janela Chrome aberta pelo programa e, se necessário, selecione unidade/contrato/módulo. Clique **Testar conexão**. A tela de histórico e o ano letivo devem ser reconhecidos. O navegador é separado das outras sessões Chrome.
6. Selecione um aluno com histórico conhecido e clique **Testar selecionado**; confira séries encontradas, faltantes e nome. Repita com um histórico faltante e, se possível, um sem registros. O teste é somente leitura no GEMUL, mas grava o resultado local.
7. Selecione uma turma e clique **Checar / retomar**. O botão consulta apenas pendentes e erros. **Rechecar turma** consulta novamente toda a turma (ou toda a lista se selecionadas todas as turmas). O filtro de situação controla somente a exibição e os relatórios, não a população do lote. A parada termina a consulta em andamento e preserva os resultados já gravados. Após três falhas consecutivas de consulta, o lote para; confira a sessão e retome.
8. Selecione o filtro desejado (por exemplo DEVEDOR) e clique **Imprimir turma / filtro** ou **Imprimir total / filtro**. Um HTML local abre no navegador; clique Imprimir / salvar PDF para escolher a impressora ou PDF. Selecione Todos para ver também erros e pendências. O relatório não é um documento oficial do GEMUL.

## Situações
- REGULAR: todas as séries anteriores têm registro cadastrado de Ensino Fundamental.
- DEVEDOR: uma ou mais séries exigidas não têm registro na tabela reconhecida.
- SEM EXIGÊNCIA: 1º ano; não há séries anteriores, dispensando consulta remota.
- ERRO / REVISAR: consulta não confirmada, divergência de identidade, estrutura inesperada ou série da turma não reconhecida. Nunca é convertido automaticamente em devedor.
- PENDENTE: não processado para a lista atual. Uma falha de conexão antes do lote não altera classificações anteriores.

## Dados, privacidade e recuperação
A pasta `dados` contém SQLite e relatórios HTML locais, com dados escolares pessoais. Não é criptografada; mantenha em local institucional autorizado e com acesso restrito. Não publique nem envie os arquivos reais ao GitHub. Não há telemetria própria nem armazenamento de senhas. O Chrome acessa o GEMUL normalmente; não há bypass de autenticação. Para backup, feche o programa e copie a pasta `dados`. A pasta de dados acompanha esta instalação; ao trocar a pasta ou versão, preserve-a. Resultados antigos são exibidos com data/hora da consulta; reconsulte para atualizar. O software não verifica se a lista de entrada representa toda a escola.

## Validação
`TESTAR.bat` executa testes unitários com dados fictícios e gera `testes.txt`. A extração foi testada também com o HTML real fornecido (séries 1–4 presentes; regular para 5º ano). Não há HTML real nem lista de alunos embutidos no ZIP. Ainda falta validar a navegação real autenticada e a interface no Windows. A forma real de exibição de um histórico totalmente vazio precisa ser confirmada. Uma tabela ausente ou desconhecida gera revisão, não dívida. A busca usa uma página limpa para cada aluno para evitar dados antigos e espera pelo POST de consulta acionado pelo Tab. A consulta é sequencial, com pequena pausa entre alunos.

## Feedback do piloto
Informe se a conexão passou e se os três casos conferem. Em caso de erro, copie a mensagem exibida e envie `testes.txt` se necessário (sem dados pessoais reais). Não envie a base SQLite ou relatórios nominativos. Não execute o lote inteiro antes de conferir os testes operacionais individuais.

## Identidade
Nome proposto: HistoryAudit. Versão 0.1.0. Repositório sugerido: `HistoryAudit` (privado, ainda não criado); raiz local a definir. Nenhum commit ou push efetuado. Integração com Portable Starter e reutilização literal dos módulos antigos ainda não realizadas, pois fontes anteriores não foram disponibilizadas nesta execução.
