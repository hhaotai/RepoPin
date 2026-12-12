'use strict';
const vscode = require('vscode');
const {spawn} = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');

let recent = null;
const servers = new Map();
const config = () => vscode.workspace.getConfiguration('repopin');

function interpreter(root) {
  const chosen = config().get('python', '').trim();
  if (chosen) {
    if (!path.isAbsolute(chosen)) throw new Error('请在 repopin.python 设置 Python 绝对路径。');
    return chosen;
  }
  const local = path.join(root, '.venv', ...(process.platform === 'win32' ?
    ['Scripts', 'python.exe'] : ['bin', 'python']));
  return fs.existsSync(local) ? local : (process.platform === 'win32' ? 'python' : 'python3');
}

async function directory(uri) {
  if (!vscode.workspace.isTrusted) throw new Error('请先确认此工作区可信。');
  const folders = vscode.workspace.workspaceFolders || [];
  const editor = vscode.window.activeTextEditor;
  const current = uri || editor?.document.uri;
  let folder = current ? vscode.workspace.getWorkspaceFolder(current) : undefined;
  if (!folder) folder = folders.length === 1 ? folders[0] : await vscode.window.showWorkspaceFolderPick();
  if (!folder || folder.uri.scheme !== 'file') throw new Error('请打开一个本地项目。');
  return uri && uri.scheme === 'file' && vscode.workspace.getWorkspaceFolder(uri) ? uri.fsPath : folder.uri.fsPath;
}

function processFor(root, moduleName, args = []) {
  return spawn(interpreter(root), ['-I', '-X', 'utf8', '-m', moduleName, ...args], {
    cwd: root, shell: false, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe']
  });
}

function lookup(root, request, token) {
  return new Promise((resolve, reject) => {
    const child = processFor(root, 'repopin.editor');
    const dispose = token.onCancellationRequested(() => child.kill());
    let output = '', errors = '';
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', data => { output += data; });
    child.stderr.on('data', data => { errors = (errors + data).slice(-1200); });
    child.on('error', reject);
    child.stdin.on('error', () => {});
    child.on('close', code => {
      dispose.dispose();
      if (token.isCancellationRequested) return resolve(null);
      if (code !== 0) return reject(new Error(errors || '请检查 repopin.python 并安装 RepoPin。'));
      try { resolve(JSON.parse(output)); } catch { reject(new Error('RepoPin 返回格式错误。')); }
    });
    child.stdin.end(JSON.stringify({...request, budget: config().get('budget', 6000)}));
  });
}

async function choose(result) {
  if (!result) return vscode.window.showInformationMessage('请先定位一次报错。');
  const {root, rows} = result;
  const entries = rows.flatMap(row => row.spans.map(s => ({
    label: '$(file-code) ' + row.path + '  L' + s.start + '–' + s.end,
    description: row.hits.join(' · '),
    detail: s.code.trim().split('\n')[0]?.slice(0, 120),
    row, s
  })));
  if (!entries.length) return vscode.window.showInformationMessage('没有找到可显示的片段，试试文件名或具体函数名。');
  const copy = {label: '$(copy) 选择多段代码并复制 Markdown'};
  const picked = await vscode.window.showQuickPick([...entries, copy], {
    title: 'RepoPin · ' + rows.length + ' 个文件 · ' + entries.length + ' 处候选',
    matchOnDescription: true, matchOnDetail: true, placeHolder: '回车跳转，或选择复制多段代码'
  });
  if (!picked) return;
  const selected = picked === copy
    ? await vscode.window.showQuickPick(entries, {canPickMany: true, title:'选中要复制的代码片段'})
    : [picked];
  if (!selected?.length) return;
  const chunks = [];
  for (const {row, s} of selected) {
    const target = path.resolve(root, row.path);
    const relative = path.relative(fs.realpathSync(root), fs.realpathSync(target));
    if (relative.startsWith('..') || path.isAbsolute(relative)) throw new Error('路径不在项目内。');
    const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(target));
    const range = new vscode.Range(s.start-1, 0, s.end-1, doc.lineAt(s.end-1).text.length);
    const code = doc.getText(range).replace(/\r\n/g, '\n');
    if (code !== s.code) throw new Error('内容发生变化，请保存文件并重新定位。');
    if (picked !== copy) {
      const editor = await vscode.window.showTextDocument(doc, {preview: true});
      editor.selection = new vscode.Selection(range.start, range.end);
      editor.revealRange(range, vscode.TextEditorRevealType.InCenter);
      return;
    }
    const fence = '~'.repeat(Math.max(3, ...Array.from(code.matchAll(/~+/g), m => m[0].length+1)));
    chunks.push('### ' + row.path + ' · L' + s.start + '–' + s.end + '\n' +
      fence + row.lang + '\n' + code + '\n' + fence);
  }
  await vscode.env.clipboard.writeText(chunks.join('\n\n'));
  vscode.window.showInformationMessage('RepoPin · 已复制 ' + chunks.length + ' 处代码。');
}

async function locate(source) {
  const root = await directory();
  const editor = vscode.window.activeTextEditor;
  let query = source === 'clipboard' ? await vscode.env.clipboard.readText() :
    (editor && !editor.selection.isEmpty ? editor.document.getText(editor.selection) : '');
  if (!query.trim()) query = await vscode.window.showInputBox({prompt:'RepoPin · 输入一个问题、文件名或函数名'});
  if (!query?.trim()) return;
  if (query.length > 24000) throw new Error('请缩短到 24,000 字符以内。');
  const data = await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,
    title:'RepoPin · 正在读取已保存的代码', cancellable:true}, (_, token) =>
    lookup(root, {query, changed:source === 'changed'}, token));
  if (!data) return;
  recent = {root, rows:data.rows};
  await choose(recent);
}

async function resume() {
  const root = await directory();
  const read = request => vscode.window.withProgress({location:vscode.ProgressLocation.Notification,
    title:'RepoPin · 读取本机任务', cancellable:true}, (_,token)=>lookup(root,request,token));
  const list = await read({action:'tasks'});
  if (!list) return;
  if (!list.tasks.length) return vscode.window.showInformationMessage('请先在同一项目的工作台或 MCP 保存排查进度。');
  const picked = await vscode.window.showQuickPick(list.tasks.map(t=>({
    label:t.title,description:t.task_id+' · r'+t.revision,task:t})),{title:'RepoPin · 继续排查'});
  if (!picked) return;
  const result = await read({action:'resume',task_id:picked.task.task_id});
  if (!result) return;
  const rows = Object.values(result.evidence).sort((a,b)=>Number(!!a.code)-Number(!!b.code)).map(ref=>({
    label:(ref.code?'$(file-code) ':'$(warning) ')+ref.path,
    description:ref.status+' · L'+ref.original.join('–')+' → '+(ref.start||ref.hint||'不可见'),
    detail:ref.note,ref
  }));
  for (const finding of result.findings) rows.push({
    label:(finding.status==='review'?'$(warning) 待复核':'$(book) 出处一致')+' · '+finding.text,
    detail:finding.reason_path.join(' → ')||finding.kind,ref:result.evidence[finding.reason_path.at(-1)||finding.evidence_ids[0]]
  });
  const selected = await vscode.window.showQuickPick(rows,{
    title:'RepoPin · '+result.review_count+' 条判断待复核 · '+result.title,
    placeHolder:[result.question,result.next_step].filter(Boolean).join(' · ')||'选择依据查看已保存的源码'
  });
  if (!selected) return;
  const ref=selected.ref, line=ref?.start||ref?.hint;
  if (!line) return vscode.window.showInformationMessage('此项没有可直接跳转的源码，请在工作台查看依赖。');
  const file=path.resolve(root,ref.path);
  const relative=path.relative(fs.realpathSync(root),fs.realpathSync(file));
  if (relative.startsWith('..')||path.isAbsolute(relative)) throw new Error('路径不在项目内。');
  const doc=await vscode.workspace.openTextDocument(vscode.Uri.file(file));
  if (doc.isDirty) throw new Error('请先保存编辑器中的改动并重新接手。');
  const range=new vscode.Range(line-1,0,(ref.end||line)-1,doc.lineAt((ref.end||line)-1).text.length);
  if (ref.code && doc.getText(range).replace(/\r\n/g,'\n')!==ref.code) throw new Error('文件已变动，请重新接手。');
  await vscode.window.showTextDocument(doc,{selection:range,preview:true});
}

async function openWorkbench(uri) {
  const root = await directory(uri);
  if (servers.has(root)) {
    const existing = servers.get(root);
    if (existing.url) await vscode.env.openExternal(vscode.Uri.parse(existing.url));
    return;
  }
  const child = processFor(root, 'repopin.workbench', [root, '--no-browser']);
  const instance = {child, url:null}; servers.set(root,instance);
  let data = '', errors = '';
  child.stdin.end();
  child.stderr.on('data', part => {errors = (errors + part).slice(-500);});
  child.stdout.on('data', part => {
    data += part;
    const match = data.match(/http:\/\/127\.0\.0\.1:\d+\//);
    if (!instance.url && match) {
      instance.url = match[0];
      setTimeout(() => {if (servers.get(root) === instance) vscode.env.openExternal(vscode.Uri.parse(instance.url));}, 900);
    }
  });
  child.on('error', err => vscode.window.showErrorMessage(err.message));
  child.on('close', code => {
    servers.delete(root);
    if (code && !instance.url) vscode.window.showErrorMessage(errors || '工作台启动失败，请安装 RepoPin UI 依赖。');
  });
}

function activate(context) {
  const actions = {
    resume,
    locate: () => locate('selection'), clipboard: () => locate('clipboard'),
    changed: () => locate('changed'), last: () => choose(recent), workbench: openWorkbench
  };
  for (const [name, handler] of Object.entries(actions)) {
    context.subscriptions.push(vscode.commands.registerCommand('repopin.' + name, async (...args) => {
      try {await handler(...args);} catch (e) {vscode.window.showErrorMessage('RepoPin · ' + e.message);}
    }));
  }
}
function deactivate() {
  for (const {child} of servers.values()) child.kill();
  servers.clear();
  recent = null;
}
module.exports = {activate, deactivate};
