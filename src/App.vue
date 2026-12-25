<script setup lang="ts">
import {ref,shallowRef,reactive,computed,watch,onMounted,onBeforeUnmount,nextTick} from 'vue'
import {AudioLines,FilePlus2,FolderOpen,Import,Save,Settings,Play,Pause,StepForward,StepBack,Maximize,Volume2,VolumeX,RotateCcw,RotateCw,X,Plus,History,Undo2,Redo2,Mic,Subtitles,Upload,Search,ChevronDown,ChevronUp,ListFilter,Trash2,Check,Repeat2,Download,Scissors,Pencil,Music2,PanelLeft,RefreshCw,Folder,ArrowRight,Info,LocateFixed,Headphones,Bookmark,CheckSquare,Square,FileText,Ellipsis} from 'lucide-vue-next'
import Timeline from './Timeline.vue'
const api={...window.sg,call:(op:string,d:any={})=>window.sg.call(op,JSON.parse(JSON.stringify(d)))},media=shallowRef<any>(),video=ref<HTMLVideoElement>(),timeline=ref<any>(),viewer=ref<HTMLElement>()
const meta=computed(()=>media.value?.meta),length=computed(()=>meta.value?.duration||0)
const path=ref(''),file=ref(''),track=ref(0),time=ref(0),playing=ref(false),volume=ref(.85),muted=ref(false),speed=ref(1),scale=ref(1)
const width=ref(38),height=ref(38),busy=ref(''),progress=ref(0),error=ref(''),status=ref('就绪'),panel=ref(''),prefs=ref<any>({recent:[],installed:[]}),hidden=ref<boolean[]>([]),locks=ref<boolean[]>([])
let retry:(()=>any)|null=null,frames=new Float64Array(),raf=0,saving=0,dirty=ref(false)
const empty=()=>({words:[] as any[],raw:[] as any[],cuts:[] as any[],mutes:[] as any[],captions:[] as any[],marks:[] as number[]})
const state=ref(empty()),selection=ref<any[]>([])
const nowCaption=computed(()=>state.value.captions.find(s=>time.value>=s.a&&time.value<s.b)?.text)
function fmt(us:number){const ms=Math.floor(us/1000);return [Math.floor(ms/3600000),Math.floor(ms/60000)%60,Math.floor(ms/1000)%60].map(n=>String(n).padStart(2,'0')).join(':')+'.'+String(ms%1000).padStart(3,'0')}
function fail(e:any){error.value=String(e.message||e).replace(/^Error invoking remote method 'sg': Error: /,'')}
async function run(name:string,fn:()=>Promise<any>){
 if(busy.value)return
 busy.value=name;error.value='';progress.value=0
 try{await fn();status.value=name+'完成'}catch(e){fail(e);retry=()=>run(name,fn)}finally{busy.value='';progress.value=0}
}
const settings=async()=>prefs.value=await api.call('settings')
onMounted(()=>{settings();api.listen(d=>{busy.value=d.stage;progress.value=d.progress});window.addEventListener('keydown',key)})
onBeforeUnmount(()=>{cancelAnimationFrame(raf);window.removeEventListener('keydown',key)})
const base=()=>({path:path.value,track:track.value,fingerprint:meta.value?.fingerprint})
function project(){return {...base(),version:1,history:undoList.value.slice(-3),dict:dict.value,plans:plans.value,disabled:disabled.value,meta:meta.value,state:state.value,time:time.value}}
function change(){remember();dirty.value=true;clearTimeout(saving);saving=window.setTimeout(auto,550)}
async function auto(){if(media.value)await api.call('auto',{project:project()}).catch(fail)}
async function save(as=false){if(!media.value)return;try{const f=await api.call('save',{file:as?'':file.value,project:project()});if(f){file.value=f;dirty.value=false;status.value='项目已保存';settings()}}catch(e){fail(e)}}
async function load(f:string,restore?:any,proxy=false){
 if(!f)return
 const pr=restore?.project,t=pr?.track||0
 const data=await api.call('open',{path:f,track:t,proxy})
 if(pr&&pr.meta.fingerprint!==data.meta.fingerprint)throw Error('素材指纹不匹配，项目未替换')
 video.value?.pause()
 frames=data.frames?new Float64Array(new BigInt64Array(Uint8Array.from(atob(data.frames),c=>c.charCodeAt(0)).buffer).map(x=>x).buffer):new Float64Array()
 if(data.frames)frames=Float64Array.from(new BigInt64Array(frames.buffer) as any,(x:any)=>Number(x))
 media.value={...data,track:t};path.value=f;file.value=restore?.file||'';track.value=t
 query.value='';playlist=[];state.value=pr?.state||empty();last=snapshot();undoList.value=pr?.history||[];redoList.value=[];if(pr?.dict)dict.value=pr.dict;plans.value=pr?.plans||{};disabled.value=pr?.disabled||[];ignored.value=[];pauses.value=[];selection.value=[];time.value=pr?.time||0;dirty.value=false;panel.value=''
 await nextTick();settings();await auto()
}
function fresh(){if(dirty.value&&!confirm('放弃未保存的更改？'))return;clearTimeout(saving);video.value?.pause();media.value=null;path.value=file.value='';state.value=empty();last=snapshot();undoList.value=[];redoList.value=[];pauses.value=[];selection.value=[];time.value=0;dirty.value=false;settings()}
function open(op='pick',arg?:any){
 if(dirty.value&&!confirm('当前项目有未保存的更改，继续打开？'))return
 run('打开素材',async()=>{let d=op==='drop'?await api.drop(arg):await api.call(op,arg);if(d)await load(typeof d==='string'?d:d.project.path,d.project?d:undefined)})
}
function proxy(){if(!media.value||media.value.proxy){fail('预览解码失败');return}
 setTimeout(()=>run('兼容预览',()=>load(path.value,{file:file.value,project:project()},true)),100)}
async function visible(a:number,b:number,count:number){
 if(busy.value||!meta.value?.video)return
 const m=media.value
 try{const data=await api.call('thumbs',{...base(),a,b,count});if(m===media.value)timeline.value.sprite(data,a,b)}catch{}
}
function resize(horizontal:boolean,e:PointerEvent){
 const move=(ev:PointerEvent)=>{if(horizontal)width.value=Math.min(60,Math.max(29,ev.clientX/innerWidth*100));else height.value=Math.min(58,Math.max(25,(innerHeight-ev.clientY)/innerHeight*100))}
 window.addEventListener('pointermove',move);window.addEventListener('pointerup',()=>window.removeEventListener('pointermove',move),{once:true})
}
function seek(t:number){if(!video.value)return;time.value=Math.max(0,Math.min(length.value,Math.round(t)));video.value.currentTime=time.value/1e6}
function startTick(){playing.value=true;cancelAnimationFrame(raf);tick()}
function tick(){
 const v=video.value;if(!v)return
 time.value=Math.round(v.currentTime*1e6)
 if(!checkPlaylist()&&!v.paused)skip();if(!v.paused)raf=requestAnimationFrame(tick)
}
function toggle(){clearInterval(reverseTimer);const v=video.value;if(!v)return;playlist=[];if(v.paused)v.play().catch(fail);else v.pause()}
function frame(t:number,dir:number){
 if(!frames.length)return t+dir*10000
 let a=0,b=frames.length
 while(a<b){let mid=(a+b)>>1;if(frames[mid]<(dir===1?t+5:t-5))a=mid+1;else b=mid}
 return frames[a+(dir<0?-1:0)]??(dir>0?length.value:0)
}
function step(dir:number){video.value?.pause();seek(frame(time.value,dir))}
function split(t:number){if(!locks.value.some(Boolean)&&!state.value.marks.includes(t)){state.value.marks.push(t);change()}}
function key(e:KeyboardEvent){
 const k=e.key.toLowerCase(),cmd=e.metaKey||e.ctrlKey
 if(cmd&&k==='f'){e.preventDefault();searchBox.value?.focus();return}
 if(k==='escape'){query.value='';panel.value='';selection.value=[];return}
 if(cmd&&k==='o'){e.preventDefault();return open('project')}
 if(cmd&&k==='s'){e.preventDefault();return save(e.shiftKey)}
 if(panel.value||/INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement)?.tagName))return
 if(cmd&&k==='z'){e.preventDefault();historyMove(e.shiftKey);return}
 if(k==='delete'||k==='backspace')apply('删除')
 if(k==='i')selection.value=[{a:time.value,b:selection.value[0]?.b>time.value?selection.value[0].b:length.value}]
 if(k==='o')selection.value=[{a:selection.value[0]?.a<time.value?selection.value[0].a:0,b:time.value}]
 if(['j','k','l'].includes(k))shuttle(k)
 if(k===' '){e.preventDefault();toggle()}
 if(k==='arrowleft'||k==='arrowright')step(k==='arrowleft'?-1:1)
 if(k==='+'||k==='='||k==='-')timeline.value.scale(k==='-'?.5:2)
}
import {rows,search,overlap,duration,union,mapping,subtract} from './engine.ts'
const query=ref(''),searchBox=ref<HTMLInputElement>(),follow=ref(true),filters=ref(false),loop=ref(false),excluded=ref<string[]>([]),tab=ref('转写文本')
const options=reactive({space:true,punct:false,case:false,regex:false,multi:false,speaker:'',from:'',to:'',live:true})
const model=ref('Qwen3-ASR-1.7B-8bit'),speakers=ref(false),language=ref('Chinese'),context=ref(.5)
const wordList=computed(()=>state.value.words),sentences=computed(()=>rows(wordList.value))
const speakerNames=computed(()=>[...new Set(wordList.value.map(w=>w.speaker).filter(Boolean))])
const current=ref(-1),searchError=ref('')
const hits=computed(()=>{try{return search(wordList.value,query.value,options,state.value.cuts)}catch{return null}})
const matches=computed<any[]>(()=> (hits.value||[]).filter((m:any)=>!excluded.value.includes(m.id)))
const hitWords=computed(()=>{let s=new Set();for(const m of matches.value)for(let i=m.first;i<=m.last;i++)s.add(i);return s})
const activeIndex=computed(()=>{const a=wordList.value;let l=0,r=a.length;while(l<r){const m=(l+r)>>1;if(a[m].a<=time.value)l=m+1;else r=m}return l&&a[l-1].b>time.value?l-1:-1})
const activeRow=computed(()=>sentences.value.find(r=>r.first<=activeIndex.value&&r.last>=activeIndex.value))
watch(activeRow,r=>{if(r&&follow.value&&playing.value)document.querySelector('#r'+r.first)?.scrollIntoView({block:'nearest'})})
watch([query,options],()=>{excluded.value=[];selection.value=[];current.value=-1;nextTick(()=>jump(1))},{deep:true})
const points=computed(()=>[...state.value.marks,...[...wordList.value,...state.value.cuts,...state.value.mutes].flatMap(w=>[w.a,w.b])])
function jump(step:number){
 const n=matches.value.length
 if(!n){current.value=-1;return}
 current.value=(current.value+step+n)%n
 const m=matches.value[current.value];seek(m.a);selection.value=[]
 document.querySelector('[data-word="'+m.first+'"]')?.scrollIntoView({block:'center'})
}
function exclude(){const m=matches.value[current.value];if(!m)return;excluded.value.push(m.id);current.value--;jump(1)}
function wordClass(i:number){
 const w=wordList.value[i],m=matches.value[current.value]
 return {hit:hitWords.value.has(i),focus:m&&i>=m.first&&i<=m.last,spoken:i===activeIndex.value,deleted:state.value.cuts.some(c=>overlap(w,c)),quiet:state.value.mutes.some(c=>overlap(w,c)),review:w.review,chosen:selection.value.some(c=>overlap(w,c))}
}
function wordSelect(){
 const s=getSelection();if(!s||s.isCollapsed)return
 const range=s.getRangeAt(0),start=(range.startContainer.parentElement as HTMLElement)?.dataset.word,end=(range.endContainer.parentElement as HTMLElement)?.dataset.word
 if(start===undefined||end===undefined)return
 const first=+start,last=+end
 selection.value=[{a:wordList.value[first].a,b:wordList.value[last].b,first,last,text:wordList.value.slice(first,last+1).map(w=>w.text).join('')}]
 seek(selection.value[0].a)
}
function choose(row:any){if(selection.value.some(s=>s.a===row.a&&s.b===row.b))selection.value=selection.value.filter(s=>s.a!==row.a||s.b!==row.b);else selection.value=[...selection.value,row]}
const targets=computed(()=>selection.value.length?selection.value:matches.value[current.value]?[matches.value[current.value]]:[])
let playlist:any[]=[],clip=0
function audition(items=targets.value){
 if(!items.length)return
 playlist=union(items.map(x=>({a:x.a-context.value*1e6,b:x.b+context.value*1e6})),length.value);clip=0
 seek(playlist[0].a);video.value?.play().catch(fail)
}
function checkPlaylist(){
 if(!playlist.length)return false
 if(time.value>=playlist[clip].b){
 if(++clip>=playlist.length){clip=0;if(!loop.value){playlist=[];video.value?.pause();return true}}
 seek(playlist[clip].a)
 }
 return true
}
function recognize(range?:any,corrected?:string){
 if(state.value.words.length&&!range&&!confirm('重新识别会替换当前工作文本和字幕。保留原始记录和剪辑，继续？'))return
 panel.value=''
 run('识别',async()=>{
 const result=await api.call('asr',{...base(),asr:model.value,speakers:speakers.value,language:language.value||null,...range&&{a:range.a,b:range.b},corrected})
 if(!result.words.length)throw Error('没有可对齐的文字，请检查音轨')
 state.value.raw.push({...result,words:undefined,original:result.words.map((w:any)=>({...w})),offset:range?.a||0,model:model.value})
 state.value.words=range?[...wordList.value.filter(w=>!overlap(w,range)),...result.words].sort((x,y)=>x.a-y.a):result.words
 state.value.captions=[];tab.value='转写文本';change()
 })
}
const edit=ref<any>({})
function editRow(row:any){edit.value={...row,oldSpeaker:row.speaker,all:false,begin:row.a/1e6,end:row.b/1e6};panel.value='编辑转写'}
function correct(){
 const e=edit.value,original=wordList.value.slice(e.first,e.last+1)
 const a=Math.round(e.begin*1e6),b=Math.round(e.end*1e6)
 if(!e.text.trim()||a<0||b<=a||b>length.value)return fail('请检查文字和时间')
 if(e.all)for(const w of wordList.value)if(w.speaker===e.oldSpeaker)w.speaker=e.speaker
 const same=original.map(w=>w.text).join('').length===e.text.length&&a===e.a&&b===e.b
 if(same){let n=0;for(const w of original){w.speaker=e.speaker;w.text=e.text.slice(n,n+w.text.length);n+=w.text.length}}
 else wordList.value.splice(e.first,e.last-e.first+1,{text:e.text,a,b,speaker:e.speaker,review:true})
 state.value.words.sort((x,y)=>x.a-y.a);change();panel.value=''
}

function hasSelection(){return !getSelection()?.isCollapsed}
const undoList=shallowRef<string[]>([]),redoList=shallowRef<string[]>([])
function snapshot(){return JSON.stringify({...state.value,raw:[]})}
let last=snapshot()
function remember(){
 const now=snapshot()
 if(now!==last){undoList.value=[...undoList.value.slice(-19),last];last=now;redoList.value=[]}
}
function historyMove(reverse:boolean){
 const from=reverse?redoList:undoList,to=reverse?undoList:redoList
 if(!from.value.length)return
 to.value=[...to.value,last];last=from.value.at(-1)!;from.value=from.value.slice(0,-1)
 state.value={...JSON.parse(last),raw:state.value.raw};selection.value=[];change()
}
const edited=ref(true),map=computed(()=>mapping(length.value,state.value.cuts))
const silent=computed(()=>edited.value&&!playlist.length&&state.value.mutes.some(c=>c.a<=time.value&&time.value<c.b))
function skip(){
 if(!edited.value)return
 const c=state.value.cuts.find(c=>time.value>=c.a&&time.value<c.b)
 if(c)seek(c.b)
}
const dict=ref('嗯嗯 啊啊 嗯 啊 呃 额 哦 那个 这个 就是 然后 怎么说呢 对吧 是吧 我我我 这个这个'),plans=ref<Record<string,string>>({}),plan=ref('默认'),disabled=ref<string[]>([])
const terms=computed(()=>[...new Set(dict.value.split(/\s+/).filter(Boolean))])
const kind=ref('语气词'),pauses=ref<any[]>([]),ignored=ref<string[]>([]),threshold=ref(-40),minimum=ref(1.5),protect=ref(.08),retain=ref(.4),vad=ref(true),region=ref(false)
const candidates=computed(()=>{
 if(kind.value==='停顿')return pauses.value.filter(w=>!state.value.cuts.some(c=>overlap(w,c)))
 const words=wordList.value
 const list=search(words,terms.value.filter(w=>!disabled.value.includes(w)).join('\n'),{multi:true,live:true,space:true},state.value.cuts)
 return list.map(m=>{
 const prev=words[m.first-1],next=words[m.last+1],pure=/^[嗯呃额啊哦]+$/.test(m.text)
 const gap=!prev||m.a-prev.b>140000||/[，。！？]$/.test(prev.text)
 const isolated=!next||next.a-m.b>130000||/[，。！？]$/.test(words[m.last].text)
 const suggest=pure&&gap&&isolated&&m.b-m.a<1400000&&!words.slice(m.first,m.last+1).some(w=>w.review)
 return {...m,suggest,reason:suggest?'短促且独立':pure?'与上下文连读或对齐待核对':'可能有实际含义'}
 })
})
const available=computed(()=>candidates.value.filter(s=>!ignored.value.includes(s.id)))
function detect(){
 const target=region.value?union(selection.value):[]
 if(region.value&&!target.length)return fail('请先在时间轴选择检测区域')
 run('检测停顿',async()=>{
 const out=await api.call('silence',{...base(),threshold:threshold.value,minimum:Math.round(minimum.value*1e6),protect:Math.round(protect.value*1e6),vad:vad.value})
 pauses.value=out.filter((s:any)=>!target.length||target.some(t=>s.a>=t.a&&s.b<=t.b)).map((s:any)=>({...s,id:'p'+s.a,reason:'低能量 · 需试听'}))
 ignored.value=[];selection.value=[]
 })
}
function ignore(s:any){
 if(ignored.value.includes(s.id))ignored.value=ignored.value.filter(id=>id!==s.id)
 else {ignored.value.push(s.id);selection.value=selection.value.filter(m=>s.id!==m.id)}
}
function apply(op:string){
 let items=union(targets.value,length.value)
 if(!items.length)return
 if(locks.value[2]||op!=='静音'&&locks.value.some(Boolean))return fail('请先解锁关联轨道')
 const st=state.value
 if(op==='缩短')items=union(items.map(s=>({a:s.a+retain.value*5e5,b:s.b-retain.value*5e5})),length.value)
 if(op==='仅保留')items=subtract([{a:0,b:length.value}],items)
 const affected=op==='恢复'?duration(items)-duration(subtract(items,[...st.cuts,...st.mutes])):duration(subtract(items,op==='静音'?[...st.cuts,...st.mutes]:st.cuts))
 if(!affected)return fail('没有可更改的区间')
 if(!['静音','恢复'].includes(op)&&affected>=map.value.total)return fail('请至少保留一段素材')
 if(!confirm(op+' · '+items.length+' 段，共影响 '+(affected/1e6).toFixed(3)+' 秒\n'+items.slice(0,5).map(s=>fmt(s.a)+' — '+fmt(s.b)).join('\n')+(items.length>5?'\n…':'')))return
 if(op==='恢复'){st.cuts=subtract(st.cuts,items);st.mutes=subtract(st.mutes,items)}
 else if(op==='静音')st.mutes=union([...st.mutes,...items])
 else st.cuts=union([...st.cuts,...items])
 selection.value=[];playlist=[];current.value=matches.value.length?0:-1
 edited.value=true;skip();change()
}
function adjust(side:'a'|'b',n:number,byFrame=false){
 const x=targets.value[0];if(!x)return
 const y={...x,[side]:Math.max(0,Math.min(length.value,byFrame?frame(x[side],n):x[side]+n*1000))}
 if(y.b>y.a){selection.value=[y,...targets.value.slice(1)];seek(y[side])}
}
function splitAt(t:number){
 const a=Math.max(0,...state.value.marks.filter(m=>m<t)),b=Math.min(length.value,...state.value.marks.filter(m=>m>t))
 selection.value=[{a,b}]
}
let reverseTimer=0
function shuttle(k:string){clearInterval(reverseTimer);video.value?.pause();if(k==='j')reverseTimer=window.setInterval(()=>{if(time.value<=0)clearInterval(reverseTimer);seek(time.value-80000)},80);if(k==='l')video.value?.play()}
async function importWords(){try{const d=await api.call('dictionary');if(d)dict.value=d.join(' ')}catch(e){fail(e)}}
watch(tab,()=>{selection.value=[];query.value='';filters.value=false})
watch(kind,()=>{selection.value=[];ignored.value=[]})
function copyTime(){navigator.clipboard.writeText(fmt(time.value)).catch(fail)}
</script>
<template>
<main @dragover.prevent @drop.prevent="open('drop',$event.dataTransfer?.files[0])">
<header><div class="logo"><AudioLines/>声隙</div><span class="sep"/><button title="新建项目" @click="fresh"><FilePlus2/></button><button title="打开项目 ⌘O" @click="open('project')"><FolderOpen/></button><button title="最近打开" @click="panel='最近打开'"><History/></button><button @click="open()"><Import/>导入媒体</button><button @click="save()" :disabled="!media" title="保存 ⌘S · 另存为 ⇧⌘S"><Save/></button><i/><button title="撤销" :disabled="!undoList.length" @click="historyMove(false)"><Undo2/></button><button title="重做" :disabled="!redoList.length" @click="historyMove(true)"><Redo2/></button><strong>{{file.split('/').pop()||meta?.name||'未命名项目'}}</strong><small>{{dirty?'已自动暂存':file?'已保存':''}}</small><i/>
<button :disabled="!meta?.audio.length||!!busy" @click="recognize()"><Mic/>语音识别</button><!-- actions -->
<button title="项目与设置" @click="panel='设置'"><Settings/></button></header>
<article><aside :style="{width:width+'%'}">
<div class="tools tabs"><button v-for="name in ['转写文本','智能清理']" :class="{selected:tab===name}" @click="tab=name">{{name}}</button><i/><button title="查看原始识别" :disabled="!state.raw.length" @click="panel='原始记录'"><FileText/></button><button :class="{on:follow}" title="跟随播放" @click="follow=!follow"><LocateFixed/></button></div>
<template v-if="tab==='智能清理'">
<div class="tools"><button v-for="k in ['语气词','停顿']" :class="{on:kind===k}" @click="kind=k">{{k}}</button><i/><button v-if="kind==='语气词'" @click="panel='清理词库'">词库与方案</button><button v-else class="primary" @click="detect" :disabled="!media||!!busy">检测停顿</button></div>
<div class="filters" v-if="kind==='停顿'"><label>阈值 dB <input type="number" v-model="threshold"></label><label>最短秒 <input type="number" min=".1" step=".1" v-model="minimum"></label><label>保护秒 <input type="number" min="0" step=".01" v-model="protect"></label><label><input type="checkbox" v-model="vad">Silero VAD</label><label><input type="checkbox" v-model="region">仅选区</label></div>
<div class="tools compact"><small>{{candidates.length}} 项 · 已排除 {{candidates.length-available.length}} · 可减 {{(duration(available)/1e6).toFixed(2)}} 秒</small><i/><button @click="selection=[...available]">选全部</button><button v-if="kind==='语气词'" @click="selection=available.filter(m=>m.suggest)">选建议项</button></div>
<div class="list"><div v-if="!candidates.length" class="empty" style="padding:32px">暂无候选</div>
<div v-for="m in candidates" class="tools candidate" :class="{quiet:ignored.includes(m.id)}">
<input type="checkbox" :disabled="ignored.includes(m.id)" :checked="selection.some(s=>s.id===m.id)" @change="choose(m)">
<button @click="seek(m.a)"><code>{{fmt(m.a)}}</code><b>{{m.text}}</b></button><small :title="m.reason">{{m.suggest?'建议删除':'待确认'}} · {{((m.b-m.a)/1e6).toFixed(2)}} s</small><i/><button title="试听上下文" @click="audition([m])"><Play/></button><button @click="ignore(m)">{{ignored.includes(m.id)?'还原':'排除'}}</button></div>
</div>
<div class="tools compact">保留 <input type="number" style="width:65px" v-model="retain" min="0" step=".1"> 秒<button @click="apply('缩短')">缩短选区</button><i/><small>已选 {{selection.length}} 项 · {{(duration(selection)/1e6).toFixed(2)}} 秒</small></div>
</template>
<template v-if="tab==='转写文本'"><div class="finder"><Search/><input ref="searchBox" v-model="query" placeholder="搜索转写文本　⌘ F" @keydown.enter.prevent="jump($event.shiftKey?-1:1)"><small>{{hits===null?'正则错误':(matches.length?current+1:0)+' / '+matches.length}}</small><button title="上一项" @click="jump(-1)"><ChevronUp/></button><button title="下一项" @click="jump(1)"><ChevronDown/></button><button title="清除搜索" @click="query=''"><X/></button><button :class="{on:filters}" title="搜索选项" @click="filters=!filters"><ListFilter/></button></div>
<div class="filters" v-if="filters">
<label><input type="checkbox" v-model="options.punct">忽略标点</label><label><input type="checkbox" v-model="options.space">忽略空格</label><label><input type="checkbox" v-model="options.case">区分大小写</label><label><input type="checkbox" v-model="options.live">仅未删</label>
<label><input type="checkbox" v-model="options.regex" @change="options.multi=false">正则</label><label><input type="checkbox" v-model="options.multi" @change="options.regex=false">多关键词</label>
<textarea v-if="options.multi" v-model="query" placeholder="每行一个关键词"></textarea>
<select v-model="options.speaker"><option value="">所有人</option><option v-for="s in speakerNames">{{s}}</option></select>
<input type="number" placeholder="起始秒" v-model="options.from"><input type="number" placeholder="结束秒" v-model="options.to">
</div>
<div class="tools compact" v-if="matches.length"><button @click="selection=[...matches]">全选命中</button><button @click="selection=matches.filter(m=>!selection.some(s=>s.id===m.id))">反选</button><button @click="exclude">排除本项</button><button @click="audition(matches)">连续试听</button></div>
<div v-if="!wordList.length" class="empty"><AudioLines/><b>{{media?'从声音生成文字':'转写文本'}}</b><span>{{media?'本地识别并按字词对齐':'导入音视频即可开始'}}</span><button v-if="media" class="primary" :disabled="!!busy||!meta.audio.length" @click="recognize()"><Mic/>开始识别</button></div>
<div v-else class="list" @mouseup="wordSelect">
<section v-for="r in sentences" :key="r.first" :id="'r'+r.first" class="sentence" :class="{reading:activeRow===r}">
<div class="row"><input type="checkbox" :checked="selection.some(s=>s.a===r.a&&s.b===r.b)" @change="choose(r)"><button @click="seek(r.a)"><span class="who">{{r.speaker?'说话人 '+r.speaker:'未分配'}}</span><code>{{fmt(r.a)}}</code></button><i/><button title="试听本句" @click="audition([r])"><Headphones/></button><button title="纠正转写" @click="editRow(r)"><Pencil/></button></div>
<p><span v-for="n in r.last-r.first+1" :data-word="r.first+n-1" :class="wordClass(r.first+n-1)" @click="!hasSelection()&&seek(wordList[r.first+n-1].a)">{{wordList[r.first+n-1].text}}</span></p>
</section></div>
</template><div class="tools compact"><button title="全选" @click="selection=tab==='智能清理'?[...available]:[...sentences]"><CheckSquare/></button><button title="清空选区" @click="selection=[]"><Square/></button><button :class="{on:loop}" @click="loop=!loop" title="循环试听"><Repeat2/></button><button :disabled="!targets.length" @click="audition()"><Play/>试听</button><button :disabled="!targets.length" @click="apply('删除')"><Trash2/>删除</button><button :disabled="!targets.length" @click="apply('静音')">静音</button><button :disabled="!targets.length" @click="apply('仅保留')">仅保留</button><button :disabled="!targets.length" @click="apply('恢复')">恢复</button><!-- edits --></div>
</aside><div class="resize" @pointerdown="resize(true,$event)"></div>
<section class="preview"><div class="tools"><button @click="edited=!edited" :class="{on:edited}">{{edited?'剪辑预览':'原始素材'}}</button><code>{{fmt(edited?map.output(time):time)}} / {{fmt(edited?map.total:length)}}</code><small v-if="meta">{{meta.video?meta.video.width+' × '+meta.video.height+'　'+meta.fps.toFixed(2)+' fps'+(meta.vfr?' · VFR':''):'音频'}} {{media.proxy?' · 代理':''}}</small><i/><select v-model="scale" title="画面缩放"><option v-for="n in [1,1.5,2,.5]" :value="n">{{n===1?'适应':n*100+'%'}}</option></select></div>
<div class="screen" ref="viewer" @dblclick="viewer?.requestFullscreen()" @click="toggle">
<template v-if="media"><video ref="video" :src="media.src" :volume="volume" :muted="muted||silent" :playbackRate="speed" :style="{transform:'scale('+scale+')',opacity:hidden[1]?0:1}" @loadedmetadata="seek(time)" @error="proxy" @play="startTick" @pause="playing=false" @ended="playing=false"/>
<div v-if="!meta.video" class="empty"><Music2/><b>{{meta.name}}</b>{{fmt(time)}}</div><div v-if="nowCaption&&!hidden[0]" class="caption">{{nowCaption}}</div></template>
<div v-else class="empty"><Import/><b>拖入音频或视频</b><button class="primary" @click.stop="open()">选择本地文件</button></div>
</div>
<div class="transport"><code>{{fmt(time)}}</code><input type="range" :max="length" min="0" step="1000" :value="time" @input="seek(+($event.target as HTMLInputElement).value)"><code>{{fmt(length)}}</code></div>
<div class="tools controls"><select v-model="speed"><option v-for="n in [.5,.75,1,1.25,1.5,2]" :value="n">{{n}}×</option></select><i/><button title="后退 5 秒" @click="seek(time-5e6)"><RotateCcw/></button><button title="上一帧" @click="step(-1)"><StepBack/></button><button title="播放或暂停" @click="toggle" class="play"><component :is="playing?Pause:Play"/></button><button title="下一帧" @click="step(1)"><StepForward/></button><button title="前进 5 秒" @click="seek(time+5e6)"><RotateCw/></button><i/><button title="静音" @click="muted=!muted"><component :is="muted?VolumeX:Volume2"/></button><input type="range" min="0" max="1" step=".01" v-model.number="volume"><button title="全屏" @click="viewer?.requestFullscreen()"><Maximize/></button></div>
</section></article>
<div class="resize horizontal" @pointerdown="resize(false,$event)"></div>
<Timeline ref="timeline" :style="{height:height+'vh'}" :length="length" :time="time" :media="media" :selection="selection"  :matches="tab==='智能清理'?available:matches" :current="current" :cuts="state.cuts" :mutes="state.mutes" :captions="state.captions" :marks="state.marks" :snapPoints="points" :muted="muted" @seek="seek" @select="selection=$event" @split="split" @mute="muted=!muted" @lock="locks=$event" @visibility="hidden=$event" @visible="visible"><button title="选中播放头所在分段" @click="splitAt(time)">选片段</button><button title="复制源时间码" @click="copyTime"><Bookmark/></button><small>{{selection.length?fmt(selection[0].a)+' – '+fmt(selection[0].b):''}}</small><template v-if="targets.length"><small>{{(duration(targets)/1e6).toFixed(3)}} s</small><button @click="panel='调整选区'">微调</button></template></Timeline>
<footer><span class="dot"/>{{busy||status}}<template v-if="busy"><progress :value="progress||undefined" max="1"/><button @click="api.call('cancel')">取消</button></template><i/><small>本地处理</small><span class="sep"/>SoundGap 0.1</footer>
<div class="shade" v-if="panel" @click.self="panel=''"><section class="dialog"><div class="tools"><b>{{panel}}</b><i/><button @click="panel=''"><X/></button></div>
<template v-if="panel==='最近打开'"><button v-if="prefs.recovery" @click="open('recover')">恢复自动暂存</button><button v-for="p in prefs.recent" @click="open('recent',{path:p})">{{p.split('/').pop()}}</button></template>
<template v-if="panel==='清理词库'"><div class="row"><select @change="plan=($event.target as HTMLSelectElement).value;dict=plans[plan]"><option disabled selected>加载方案</option><option v-for="(_,k) in plans">{{k}}</option></select><input v-model="plan"><button @click="plans[plan]=dict;change()">保存方案</button></div>
<textarea v-model="dict" rows="4" placeholder="用空格或换行分隔关键词" @change="change"></textarea>
<div class="filters"><button v-for="w in terms" :class="{on:!disabled.includes(w)}" @click="disabled=disabled.includes(w)?disabled.filter(t=>t!==w):[...disabled,w]">{{w}} · {{candidates.filter(m=>m.text===w).length}}</button></div>
<div class="row"><button @click="importWords">导入 JSON</button><button @click="api.call('dictionary',{list:terms})">导出词库</button><i/><button class="primary" @click="panel='';change()">完成</button></div></template>
<template v-if="panel==='调整选区'&&targets.length"><div class="row" v-for="side in (['a','b'] as const)">{{side==='a'?'入点':'出点'}} <code>{{fmt(targets[0][side])}}</code><button v-for="n in [-1,1]" @click="adjust(side,n)">{{n}} ms</button><button v-for="n in [-1,1]" @click="adjust(side,n,true)">{{n}} 帧</button></div><button @click="audition()">试听</button></template><template v-if="panel==='原始记录'"><p v-for="record in state.raw">{{record.model}} · {{record.unaligned.length}} 个零时长单位<br>{{record.raw.map((s:any)=>s.text).join(' / ')}}</p></template>
<template v-if="panel==='编辑转写'"><textarea v-model="edit.text" rows="4"></textarea>
<label>说话人 <input v-model="edit.speaker" placeholder="输入名称或 A+B"></label><label><input type="checkbox" v-model="edit.all">同时更新同一说话人</label>
<div class="row">时间（秒）<input type="number" v-model="edit.begin" step=".01">至<input type="number" v-model="edit.end" step=".01"></div>
<small>改动长度或时间后整句标记为待核对。原始识别保留。已有字幕需重新生成。</small>
<div class="row"><button @click="recognize(edit)">局部重识别</button><button @click="recognize(edit,edit.text)">重新对齐</button><i/><button class="primary" @click="correct">保存文字</button></div></template>
<template v-if="panel==='设置'"><label>语音识别 <select v-model="model"><option v-for="m in ['Qwen3-ASR-1.7B-8bit','Qwen3-ASR-0.6B-8bit']">{{m}}</option></select></label>
<label><input type="checkbox" v-model="speakers">启用说话人区分 · Sortformer</label>
<label>试听前后各 <input type="number" min="0" max="5" step=".1" v-model="context"> 秒</label><p>模型目录 {{prefs.models}}</p></template>
</section></div>
<div class="error" v-if="error">{{error}}<button v-if="retry" @click="retry?.()">重试</button><button @click="error=''"><X/></button></div>
</main>
</template>
