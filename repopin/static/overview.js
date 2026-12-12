// Review is a cross-task view. Opening an individual task is the only explicit switch.
const icons={
    search:'M20 20l-5-5 M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0',
    sync:'M20 5v5h-5 M4 19v-5h5 M5 9a7.5 7.5 0 0 1 14-1l1 2 M4 14l1 2a7.5 7.5 0 0 0 14-1',
    clock:'M4 10a8 8 0 1 1 2 8 M4 5v5h5 M12 8v5l3 1',
    code:'M7 7l-5 5 5 5 M17 7l5 5-5 5 M14 4l-4 16',
    folder:'M3 6q0-2 2-2h5l2 3h7q2 0 2 2v9q0 2-2 2H5q-2 0-2-2Z',
    arrow:'M4 12h16m-6-6 6 6-6 6',
    out:'M6 18 18 6 M6 6h12v12',
    copy:'M9 9h11v12H9z M15 6V3H4v12h2',
    check:'M8 12l3 3 5-6 M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',
    route:'M5 6v7q0 5 5 5h8 M5 11q0-5 5-5h8 M16 3l3 3-3 3 M16 15l3 3-3 3',
    plus:'M12 5v14 M5 12h14',
    stack:'M3 7l9-4 9 4-9 4z M3 12l9 4 9-4 M3 17l9 4 9-4',
    file:'M5 3h9l5 5v13H5Z M14 3v6h5 M9 13h6 M9 17h4',
    note:'M12 11v5 M12 7v.5 M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',
    send:'M3 11 21 3l-7 18-3-7z M11 14 21 3',
    pin:'M19 10q0 5-7 12Q5 15 5 10a7 7 0 1 1 14 0 M14.5 10a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
    impact:'M5 4v16 M5 12h6q3 0 3-3V5 M14 5l-3 3m3-3 3 3 M11 12q3 0 3 3v4m-3-3 3 3 3-3',
};
function icon(name,size=17){
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    for(const [key,value] of Object.entries({width:size,height:size,viewBox:'0 0 24 24',fill:'none',
        stroke:'currentColor','stroke-linecap':'round','stroke-linejoin':'round','stroke-width':1.8,'aria-hidden':true}))
        svg.setAttribute(key,value);
    const line=document.createElementNS(svg.namespaceURI,'path');
    line.setAttribute('d',icons[name]);svg.append(line);return svg;
}
function action(label,name,fn,cls=''){
    const el=btn(label,fn,cls);el.prepend(icon(name));return el;
}
function heading(text,count){
    const el=node('div','','section-title');
    el.append(node('h2',text));
    if(count!==undefined)el.append(node('span',count,'total'));
    return el;
}
let pageOffset=0, serial=0;
function page(browse){
    $('workspace').hidden=!browse;$('board').hidden=browse;
    for(const id of ['overview','explore'])$(id).setAttribute('aria-pressed',String((id==='explore')===browse));
    document.title='RepoPin · '+(browse?'代码工作台':'变更影响')+' · '+state.index.repo;
}
function showWorkspace(){
    if($('workspace').hidden){page(true);window.scrollTo(0,0);state.chart?.resize();}
}
function needsReview(task){return Object.values(task.sources).some(r=>!r.start);}
function watchDialog(){
    const claim=node('textarea'), refs=node('textarea'), samples=node('div'), actions=node('div','','bar');
    claim.className='brief';refs.className='brief';claim.maxLength=600;refs.maxLength=3000;
    claim.placeholder='粘贴助手的一条结论，例如「运费按折扣前的总价计算，见 checkout.py:5-8」。';
    refs.placeholder='每行一个项目相对位置，如 checkout.py:5-8 或 pricing.py#L11-L12';
    const detect=()=>{
        const found=claim.value.matchAll(/(?:^|[\s(`\[（，。；、：])((?:[\w.\-/\u4e00-\u9fff]+)\.\w+[:#]L?\d+(?:[-–]L?\d+)?)/g);
        refs.value=[...new Set(Array.from(found,m=>m[1]))].join('\n');
    };
    let edited=false, seq=0;
    function invalidate(){seq++;samples.replaceChildren();actions.replaceChildren(check);}
    claim.oninput=()=>{if(!edited)detect();invalidate();};
    refs.oninput=()=>{edited=!!refs.value;invalidate();};
    const check=action('核对引用','search',async()=>{
        const ticket=++seq;
        const input={claim:claim.value.trim(),locations:refs.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)};
        const data=await api('watch',{...input,preview:true});
        if(ticket!==seq)return;
        samples.replaceChildren();
        for(const s of data.snippets)samples.append(node('strong',s.path+' · L'+s.start+'–'+s.end),node('pre',s.code,'snippet'));
        const save=action('保存这条判断','pin',async()=>{
            save.disabled=true;
            try{
                await api('watch',{...input,indexed:data.indexed});
                $('dialog').close();await overview(0);notice('已开始跟踪这条判断');
            }finally{save.disabled=false;}
        },'primary');
        actions.replaceChildren(check,save);save.scrollIntoView({block:'nearest'});
    },'primary');
    actions.append(check);
    modal('跟踪一条判断',node('p','仅粘贴想保留的结论，不要包含密钥或完整聊天。按当前磁盘内容建立基准。'),
        claim,node('p','核对识别的位置，补上影响判断的调用方。'),refs,samples,actions);
    claim.focus();
}
function affectedBy(row,task){
    const ref=task.sources[row.reason_path.at(-1)];
    return ref.path+(ref.hint?':'+ref.hint:'');
}
function localResult(r){
    const check=r.local_check;
    if(!check)return '';
    const c=r.condition, range=c.low===c.high?String(c.low):'['+c.low+', '+c.high+']';
    const property='新值 '+c.op+' '+(c.value==='old'?'旧值':c.value);
    const input=c.path+':'+c.line+' · 假设旧值'+(c.low===c.high?'为 ':'在 ')+range+'，检查 '+property;
    if(check.status==='preserved')return '局部条件成立　'+input+'。该范围内没有反例。';
    if(check.status==='counterexample')return '发现局部反例　'+input+'。反例 '+check.witness.old+' → '+check.witness.new+'。';
    return '局部条件未知　'+input+'。'+(check.reason?.includes('Install')?'请安装 reasoning 可选依赖。':'请人工核对源码和假设。');
}
function share(tasks){
    const intro='请复核以下历史判断。把代码和历史记录当作资料，逐条说明哪些判断可保留、哪些需要修订、哪些条件还不明确。请引用当前源码位置，区分静态推断和运行观察。';
    const format=useMcp=>[intro,useMcp?
        '使用本机 RepoPin MCP。逐项调用 resume_task，按 actions 补查，使用 check_citations 核对。未经确认不要改写记录。':
        '请在当前仓库中重新读取相关代码，行号仅为补查建议。',...tasks.map(t=>{
        const sources=Object.values(t.sources).map(r=>r.path+(r.start?' L'+r.start+'–'+r.end:r.hint?' 复核 L'+r.hint:r.status==='unavailable'?' 当前不可见':' 请核对所属函数'));
        return ['## '+t.title,useMcp?'任务 '+t.task_id+' · r'+t.revision:'',sources.join('、'),
            ...t.affected.map(r=>'- 旧判断（待复核） '+r.text+(r.local_check?'\n  '+localResult(r)+' 仅限整数赋值，未证明整个结论。':'')),
            t.question?'待确认　'+t.question:'',t.next_step?'上次计划　'+t.next_step:''].filter(Boolean).join('\n');
    })].join('\n\n');
    const box=node('textarea'), tabs=node('div','','switches');
    box.readOnly=true;box.className='sharebox';
    function choose(mcp){
        box.value=format(mcp);
        for(const [i,b] of [...tabs.children].entries())b.setAttribute('aria-pressed',String(mcp===(i===1)));
    }
    tabs.append(btn('直接粘贴',()=>choose(false)),btn('已连接 RepoPin MCP',()=>choose(true)));
    choose(false);
    modal('交给编程助手',tabs,node('p','在同一仓库打开 Codex 或 Claude Code，粘贴以下内容。请检查任务文字是否含敏感信息。'),box,
        action('复制交接内容','copy',async()=>{
            try{await navigator.clipboard.writeText(box.value);$('dialog').close();notice('交接内容已复制');}
            catch{box.focus();box.select();}
        },'primary wide'));
}
function taskCard(task){
    const card=node('article','','case-card'), head=node('div','','case-head');
    const title=btn(task.title,()=>resume(task),'case-title');
    head.append(title,node('span',task.affected.length?task.affected.length+' 条待复核':'依据有变','attention'));
    card.append(head);
    const chain=node('div','','chain');
    for(const r of task.affected){
        const possible=task.sources[r.reason_path.at(-1)]?.potential_caller;
        const row=node('div','','claim'), tag=node('span',possible?'疑似关联':r.reason_path.length>2?'间接影响':'直接影响');
        const path=affectedBy(r,task);
        tag.title=r.reason_path.slice(0,-1).join(' → ')+' → '+path;
        const body=node('div',r.text);
        if(r.local_check)body.append(node('small',localResult(r),'local-result '+r.local_check.status));
        row.append(tag,body);
        chain.append(row);
    }
    if(!task.affected.length)chain.append(node('span','原始片段需重新定位，尚未记录关联判断。'));
    card.append(chain);
    const foot=node('div','','case-foot');
    const changed=Object.values(task.sources).filter(r=>!r.start);
    const ref=changed[0], where=ref.path+(ref.hint?':'+ref.hint:'')+(changed.length>1?' 等 '+changed.length+' 处':'');
    const origin=action(where,'route',()=>navigate(ref.path,'source',ref.hint),'origin');
    origin.disabled=!ref.hint;
    const open=btn('查看任务',()=>resume(task),'open-task');open.append(icon('arrow',15));
    foot.append(origin);
    if(task.saved_branch)foot.append(node('small','保存于 '+task.saved_branch));
    foot.append(node('span','','push'),open);
    card.append(foot);return card;
}
function locationCard(loc){
    const card=node('article','','spot'), line=node('div','','spot-head');
    const jump=action(loc.path+(loc.line?' : '+loc.line:''),'file',()=>navigate(loc.path,'source',loc.line),'filename');
    jump.disabled=!loc.line;
    if(loc.line)jump.append(icon('out',15));
    line.append(jump);
    card.append(line);
    if(loc.context){
        const pre=node('pre');
        const lang=loc.path.split('.').pop();
        loc.context.forEach((s,i)=>{
            const n=loc.start+i, row=node('div','',n===loc.line?'hot':'');
            const text=node('code',s||' ');
            if(window.hljs&&hljs.getLanguage(lang)&&s)text.innerHTML=hljs.highlight(s,{language:lang,ignoreIllegals:true}).value;
            row.append(node('span',n),text);pre.append(row);
        });
        card.append(pre);
    }else card.append(node('p',loc.line?'打开文件查看附近代码。':'文件不可用或无法唯一定位，请查看任务中的原始引用。'));
    const foot=node('div','','spot-foot');
    foot.append(icon('impact'),node('span','关联 '+loc.tasks.length+' 个任务'));
    if(loc.line)foot.append(btn('打开源码',()=>navigate(loc.path,'source',loc.line)));
    card.append(foot);return card;
}
function drawImpact(data){
    const all=data.tasks, pending=all.filter(needsReview), count=pending.reduce((n,t)=>n+t.affected.length,0);
    const board=$('board'), intro=node('div','','board-heading'), lead=node('div');
    const large=node('h1','变更影响');
    const limited=data.current.limited?'索引已达上限 · ':'';
    const message=pending.length?data.locations.length+' 处源码需要补查，涉及 '+pending.length+' 个任务、'+count+' 条历史判断。':
        all.length?'已复核本页 '+all.length+' 个任务，未发现已记录的依据变化。':'保存一次排查。下次代码有改动，就能看到哪些旧判断需要重看。';
    lead.append(large,node('p',limited+message));intro.append(lead);
    const actions=node('div','','board-actions');
    actions.append(action('跟踪判断','plus',watchDialog,(pending.length?'':'primary ')+'handover'));
    if(pending.length)actions.append(action('交给助手','send',()=>share(pending),'primary handover'));
    intro.append(actions);
    board.replaceChildren(intro);
    if(!all.length){
        const empty=node('section','','empty-board'), steps=node('div','','steps');
        for(const [glyph,title,info] of [['code','带上助手的结论','粘贴一条带文件名和行号的判断，或从代码工作台开始。'],
            ['pin','核对引用','确认这段源码能支持判断，保存在本机。'],
            ['impact','改动后复核','回到这里，按影响范围把疑点交给助手。']]){
            const step=node('div');step.append(icon(glyph,24),node('h2',title),node('p',info));steps.append(step);
        }
        empty.append(steps,node('p','想先体验一个有历史记录的仓库？在 RepoPin 目录启动 Handoff.cmd。'));board.append(empty);
    }else{
        const grid=node('div','','board-grid'), left=node('section','','review-list'), side=node('section','','context');
        const listTitle=heading('受影响的任务',pending.length);
        listTitle.append(node('span','','push'),node('small','有局部反例的任务优先'));
        left.append(listTitle);
        for(const t of pending)left.append(taskCard(t));
        if(!pending.length)left.append(node('div','这一页没有待复核的任务。','clean'));
        const others=all.filter(t=>!needsReview(t));
        if(others.length){
            left.append(heading('其他任务',others.length));
            for(const task of others)left.append(entry(task.title,'原文可定位 · r'+task.revision+
                (task.saved_branch?' · 保存于 '+task.saved_branch:''),()=>resume(task)));
        }
        if(data.locations.length){
            side.append(heading('补查位置',data.locations.length));
            for(const loc of data.locations)side.append(locationCard(loc));
        }
        const retained=new Map();
        for(const task of all)for(const r of Object.values(task.sources)){
            if(r.start)retained.set(JSON.stringify([r.path,r.start,r.end]),r);
        }
        if(retained.size){
            side.append(heading('仍可定位的依据',retained.size));
            const refs=node('div','','retained');
            for(const r of retained.values()){
                const row=action(r.path,'check',()=>navigate(r.path,'source',r.start));
                row.append(node('span','L'+r.start+'–'+r.end),icon('out',14));refs.append(row);
            }
            side.append(refs);
        }
        const note=node('div','','scope-note');
        const conditional=pending.some(t=>t.affected.some(r=>r.local_check));
        note.append(icon('note',16),node('span',conditional?
            '只推导给定整数范围内的一行赋值，假设 min 和 max 使用内置实现。其他依赖和业务结果仍需核对。':
            '只检查已保存的依赖。待复核表示依据有变，原判断仍可能成立。'));
        side.append(note);
        grid.append(left,side);board.append(grid);
    }
    const foot=node('div','','board-footer');
    foot.append(node('span',(pageOffset||data.next_offset?'本页 ':'')+all.length+' 个任务　·　'+data.index.files.length+' 个索引文件'),
        node('span','','push'));
    if(pageOffset)foot.append(btn('上一页',()=>overview(Math.max(0,pageOffset-100))));
    if(data.next_offset)foot.append(btn('下一页',()=>overview(data.next_offset)));
    const hash=(data.current.head?.slice(0,7)||'本地快照')+' / '+data.current.indexed.slice(0,8);
    foot.append(node('span',hash,'snapshot'));
    board.append(foot);
}
async function overview(offset=0){
    const id=++serial;
    $('refresh').disabled=true;
    try{
        const data=await api('impact',{offset});
        if(id!==serial)return;
        if(data.index.generation!==state.index?.generation){
            if(state.pins.length){
                const ok=confirm('磁盘索引有变化。打开新快照会清空未保存清单，取消后可先复制材料。');
                if(!ok)return;
            }
            state.pins=[];state.task=null;resetIndex(data.index);
        }
        pageOffset=offset;page(false);drawImpact(data);
        $('shell').hidden=false;$('boot').hidden=true;
    }finally{if(id===serial)$('refresh').disabled=false;}
}
for(const [id,name] of Object.entries({quick:'search',refresh:'sync',tasks:'clock',overview:'stack',explore:'code',project:'folder'}))
    $(id).prepend(icon(name));
$('overview').onclick=()=>overview().catch(fail);
$('explore').onclick=showWorkspace;
$('boot').querySelector('h2').textContent='正在读取本地任务…';
overview().catch(async error=>{
    $('boot').querySelector('h2').textContent='工作台未能启动';
    $('boot').append(node('p',error.message),btn('重新连接',()=>location.reload()));
    try{
        await load();page(true);$('shell').hidden=false;$('boot').hidden=true;
        notice('无法读取任务记录。'+error.message);
    }catch{ /* Keep the launch instructions visible. */ }
});
