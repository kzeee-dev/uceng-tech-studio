import {useEffect,useState} from "react";
import {AudioLines,CheckCircle2,Copy,FileAudio,LoaderCircle,RefreshCw,Upload,Workflow} from "lucide-react";

type WhisperStatus={available:boolean;compiled_backend:string;binary:string|null;model_configured:boolean;model_path:string|null;preferred_backend:string;supported_backends:string[]};
type TranscriptResult={text:string;backend:string;language:string};

export default function WhisperWorkspace(){
 const[status,setStatus]=useState<WhisperStatus|null>(null);
 const[file,setFile]=useState<File|null>(null);
 const[language,setLanguage]=useState("id");
 const[backend,setBackend]=useState("auto");
 const[result,setResult]=useState<TranscriptResult|null>(null);
 const[loading,setLoading]=useState(false);
 const[error,setError]=useState("");
 const[notice,setNotice]=useState("");
 const[copied,setCopied]=useState(false);
 async function loadStatus(){setError("");try{const r=await fetch("/api/whisper/status");const d=await r.json();if(!r.ok)throw new Error(d.detail||"Status Whisper gagal dibaca.");setStatus(d);}catch(e){setError(e instanceof Error?e.message:"Backend tidak dapat dihubungi.");}}
 useEffect(()=>{void loadStatus();},[]);
 async function transcribe(e:React.FormEvent){e.preventDefault();if(!file)return;setLoading(true);setError("");setNotice("");setResult(null);const body=new FormData();body.append("file",file);try{const params=new URLSearchParams({language,backend});const r=await fetch("/api/whisper/transcribe?"+params.toString(),{method:"POST",body});const d=await r.json();if(!r.ok)throw new Error(d.detail||"Transkripsi gagal.");setResult(d);setNotice("Transkripsi selesai. Periksa kembali nama, istilah teknis, dan angka sebelum digunakan.");}catch(e){setError(e instanceof Error?e.message:"Transkripsi gagal. Periksa koneksi backend dan konfigurasi Whisper.");}finally{setLoading(false);}}
 async function copy(){if(!result)return;try{await navigator.clipboard.writeText(result.text);setCopied(true);window.setTimeout(()=>setCopied(false),1600);}catch{setError("Clipboard tidak tersedia pada browser ini.");}}
 const size=(n:number)=>n>=1048576?(n/1048576).toFixed(1)+" MB":(n/1024).toFixed(0)+" KB";
 const ready=Boolean(status?.available&&status?.model_configured);
 return <><section className="studio-intro"><div><small className="eyebrow">LOCAL WHISPER · CPU + VULKAN</small><h2>Ubah audio jadi <em>teks transkrip.</em></h2><p>Transkripsi berjalan di mesin lokal menggunakan whisper.cpp. Pilih bahasa dan backend; mode Auto mencoba Vulkan jika tersedia lalu kembali ke CPU bila gagal.</p></div><div className="studio-icon"><AudioLines size={31}/></div></section>
 <div className="whisper-layout"><form className="panel studio-form" onSubmit={transcribe}><small className="eyebrow">TRANSCRIPTION INPUT</small><h3>File audio / video</h3><label className="whisper-file"><Upload size={19}/><span>{file?file.name:"Pilih file dari perangkat"}</span><input type="file" accept=".wav,.mp3,.m4a,.aac,.ogg,.flac,.mp4,.mov,.mkv,.webm,audio/*,video/*" onChange={e=>{setFile(e.target.files?.[0]||null);setResult(null);setError("");}}/></label>{file&&<p className="form-note">{file.type||"Media"} · {size(file.size)}{file.size>100*1024*1024?" · Melebihi batas 100 MB":""}</p>}
 <label>Bahasa audio<select value={language} onChange={e=>setLanguage(e.target.value)}><option value="id">Indonesia</option><option value="en">English</option><option value="auto">Deteksi otomatis</option><option value="ja">Japanese</option><option value="zh">Chinese</option><option value="ko">Korean</option><option value="es">Spanish</option><option value="fr">French</option></select></label>
 <label>Mode pemrosesan<select value={backend} onChange={e=>setBackend(e.target.value)}><option value="auto">Auto · Vulkan lalu CPU fallback</option><option value="cpu">CPU · kompatibilitas tertinggi</option><option value="vulkan">Vulkan · wajib tersedia</option></select></label>
 <button className="primary generate-button" disabled={!file||loading||!ready||file.size>100*1024*1024}>{loading?<><LoaderCircle className="spin" size={16}/>Memproses audio...</>:"Mulai transkripsi lokal"}</button>
 <p className="form-note">Format: WAV, MP3, M4A, AAC, OGG, FLAC, MP4, MOV, MKV, WEBM. Maksimal 100 MB per file. Durasi proses bergantung pada panjang media, model, dan kemampuan perangkat.</p>
 {backend==="vulkan"&&status?.compiled_backend!=="vulkan"&&<p className="form-note whisper-warning">Binary saat ini belum terdeteksi dibangun dengan Vulkan. Pilih Auto/CPU atau build ulang whisper.cpp.</p>}
 </form>
 <section className="panel whisper-status-panel"><div className="library-heading"><div><small className="eyebrow">ENGINE DIAGNOSTICS</small><h3>Status Whisper.cpp</h3></div><button className="copy-button" type="button" onClick={()=>void loadStatus()}><RefreshCw size={14}/>Periksa</button></div>
 {status?<><div className="whisper-status-grid"><div><span>CLI</span><b className={status.available?"good":"bad"}>{status.available?"Tersedia":"Belum terpasang"}</b></div><div><span>Model multilingual</span><b className={status.model_configured?"good":"bad"}>{status.model_configured?"Siap":"Belum diatur"}</b></div><div><span>Backend binary</span><b>{status.compiled_backend.toUpperCase()}</b></div><div><span>Mode pilihan</span><b>{status.preferred_backend.toUpperCase()}</b></div></div><p className="form-note">CLI: {status.binary||"—"}</p><p className="form-note">Model: {status.model_path||"WHISPER_MODEL_PATH belum diarahkan ke file model"}</p>{!ready&&<div className="error-output"><b>Whisper belum siap</b><p>{!status.available?"Build CLI dengan scripts/build-whisper.sh.":"Unduh model Whisper multilingual dan atur WHISPER_MODEL_PATH di backend/.env."}</p></div>}</>:<div className="empty-output compact"><LoaderCircle className="spin"/><span>Memeriksa engine...</span></div>}
 {error&&<div className="error-output whisper-error">{error}</div>}{notice&&<div className="trend-notice">{notice}</div>}
 </section></div>
 {result&&<section className="panel whisper-result"><div className="output-head"><div><small className="eyebrow">TRANSCRIPTION OUTPUT</small><h3>Hasil transkripsi</h3></div><button className="copy-button" type="button" onClick={()=>void copy()}><Copy size={14}/>{copied?"Tersalin":"Salin teks"}</button></div><div className="whisper-result-meta"><span><CheckCircle2 size={14}/> Selesai</span><span>Backend: {result.backend.toUpperCase()}</span><span>Bahasa: {result.language}</span></div><pre className="script-result">{result.text}</pre></section>}
 </>;
}
