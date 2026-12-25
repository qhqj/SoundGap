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
const state=ref(empty()),selection=ref<any[]>([]),matches=ref<any[]>([]),current=ref(-1),points=computed(()=>state.value.marks)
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
function project(){return {...base(),version:1,meta:meta.value,state:state.value,time:time.value}}
function change(){dirty.value=true;clearTimeout(saving);saving=window.setTimeout(auto,550)}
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
 state.value=pr?.state||empty();selection.value=[];time.value=pr?.time||0;dirty.value=false;panel.value=''
 await nextTick();settings();await auto()
}
function fresh(){if(dirty.value&&!confirm('放弃未保存的更改？'))return;clearTimeout(saving);video.value?.pause();media.value=null;path.value=file.value='';state.value=empty();selection.value=[];time.value=0;dirty.value=false;settings()}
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
 if(!v.paused)raf=requestAnimationFrame(tick)
}
function toggle(){const v=video.value;if(!v)return;if(v.paused)v.play().catch(fail);else v.pause()}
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
 if(k==='escape'){panel.value='';selection.value=[];return}
 if(cmd&&k==='o'){e.preventDefault();return open('project')}
 if(cmd&&k==='s'){e.preventDefault();return save(e.shiftKey)}
 if(panel.value||/INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement)?.tagName))return
 if(k===' '){e.preventDefault();toggle()}
 if(k==='arrowleft'||k==='arrowright')step(k==='arrowleft'?-1:1)
 if(k==='+'||k==='='||k==='-')timeline.value.scale(k==='-'?.5:2)
}
</script>
<template>
<main @dragover.prevent @drop.prevent="open('drop',$event.dataTransfer?.files[0])">
<header><div class="logo"><AudioLines/>声隙</div><span class="sep"/><button title="新建项目" @click="fresh"><FilePlus2/></button><button title="打开项目 ⌘O" @click="open('project')"><FolderOpen/></button><button title="最近打开" @click="panel='最近打开'"><History/></button><button @click="open()"><Import/>导入媒体</button><button @click="save()" :disabled="!media" title="保存 ⌘S · 另存为 ⇧⌘S"><Save/></button><i/><strong>{{file.split('/').pop()||meta?.name||'未命名项目'}}</strong><small>{{dirty?'已自动暂存':file?'已保存':''}}</small><i/>
<!-- actions -->
<button title="项目与设置" @click="panel='设置'"><Settings/></button></header>
<article><aside :style="{width:width+'%'}">
<!-- text -->
<div class="tools"><b>转写文本</b></div><div class="empty"><AudioLines/><b>转写文本</b>导入音视频即可开始</div>
</aside><div class="resize" @pointerdown="resize(true,$event)"></div>
<section class="preview"><div class="tools"><b>预览</b><small v-if="meta">{{meta.video?meta.video.width+' × '+meta.video.height+'　'+meta.fps.toFixed(2)+' fps'+(meta.vfr?' · VFR':''):'音频'}} {{media.proxy?' · 代理':''}}</small><i/><select v-model="scale" title="画面缩放"><option v-for="n in [1,1.5,2,.5]" :value="n">{{n===1?'适应':n*100+'%'}}</option></select></div>
<div class="screen" ref="viewer" @dblclick="viewer?.requestFullscreen()" @click="toggle">
<template v-if="media"><video ref="video" :src="media.src" :volume="volume" :muted="muted" :playbackRate="speed" :style="{transform:'scale('+scale+')',opacity:hidden[1]?0:1}" @loadedmetadata="seek(time)" @error="proxy" @play="startTick" @pause="playing=false" @ended="playing=false"/>
<div v-if="!meta.video" class="empty"><Music2/><b>{{meta.name}}</b>{{fmt(time)}}</div><div v-if="nowCaption&&!hidden[0]" class="caption">{{nowCaption}}</div></template>
<div v-else class="empty"><Import/><b>拖入音频或视频</b><button class="primary" @click.stop="open()">选择本地文件</button></div>
</div>
<div class="transport"><code>{{fmt(time)}}</code><input type="range" :max="length" min="0" step="1000" :value="time" @input="seek(+($event.target as HTMLInputElement).value)"><code>{{fmt(length)}}</code></div>
<div class="tools controls"><select v-model="speed"><option v-for="n in [.5,.75,1,1.25,1.5,2]" :value="n">{{n}}×</option></select><i/><button title="后退 5 秒" @click="seek(time-5e6)"><RotateCcw/></button><button title="上一帧" @click="step(-1)"><StepBack/></button><button title="播放或暂停" @click="toggle" class="play"><component :is="playing?Pause:Play"/></button><button title="下一帧" @click="step(1)"><StepForward/></button><button title="前进 5 秒" @click="seek(time+5e6)"><RotateCw/></button><i/><button title="静音" @click="muted=!muted"><component :is="muted?VolumeX:Volume2"/></button><input type="range" min="0" max="1" step=".01" v-model.number="volume"><button title="全屏" @click="viewer?.requestFullscreen()"><Maximize/></button></div>
</section></article>
<div class="resize horizontal" @pointerdown="resize(false,$event)"></div>
<Timeline ref="timeline" :style="{height:height+'vh'}" :length="length" :time="time" :media="media" :selection="selection" :matches="matches" :current="current" :cuts="state.cuts" :mutes="state.mutes" :captions="state.captions" :marks="state.marks" :snapPoints="points" :muted="muted" @seek="seek" @select="selection=$event" @split="split" @mute="muted=!muted" @lock="locks=$event" @visibility="hidden=$event" @visible="visible"><small>{{selection.length?fmt(selection[0].a)+' – '+fmt(selection[0].b):''}}</small></Timeline>
<footer><span class="dot"/>{{busy||status}}<template v-if="busy"><progress :value="progress||undefined" max="1"/><button @click="api.call('cancel')">取消</button></template><i/><small>本地处理</small><span class="sep"/>SoundGap 0.1</footer>
<div class="shade" v-if="panel" @click.self="panel=''"><section class="dialog"><div class="tools"><b>{{panel}}</b><i/><button @click="panel=''"><X/></button></div>
<template v-if="panel==='最近打开'"><button v-if="prefs.recovery" @click="open('recover')">恢复自动暂存</button><button v-for="p in prefs.recent" @click="open('recent',{path:p})">{{p.split('/').pop()}}</button></template>
<template v-if="panel==='设置'"><p>模型目录 {{prefs.models}}</p></template>
</section></div>
<div class="error" v-if="error">{{error}}<button v-if="retry" @click="retry?.()">重试</button><button @click="error=''"><X/></button></div>
</main>
</template>
