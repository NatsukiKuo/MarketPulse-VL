import { useState, useRef, useEffect } from 'react'
import axios from 'axios'
import {
  Upload,
  FileText,
  CheckCircle2,
  AlertTriangle,
  Loader2,
  BrainCircuit,
  Sparkles,
  ShieldCheck,
  FileSearch,
  ArrowRight,
  Zap,
  LayoutDashboard,
  History,
  Settings,
  Plus,
  TrendingUp,
  Target,
  Calculator,
  Copy,
  Check,
  RefreshCw,
  Download,
  Clock,
  Layers,
  ChevronRight,
  Trash2,
  Eye,
  Cpu,
} from 'lucide-react'
import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'
import { motion, AnimatePresence } from 'framer-motion'

function cn(...inputs: (string | undefined | null | false)[]) {
  return twMerge(clsx(inputs))
}

function safeText(val: any): string {
  if (val === null || val === undefined) return ''
  if (typeof val === 'string' || typeof val === 'number' || typeof val === 'boolean') {
    return String(val)
  }
  if (Array.isArray(val)) return val.map(safeText).join('；')
  if (typeof val === 'object') {
    return Object.entries(val)
      .map(([k, v]) => `${k}: ${safeText(v)}`)
      .join(' | ')
  }
  return String(val)
}

function parseMetricChips(raw: any): { label: string; value: string }[] {
  const str = safeText(raw).trim()
  if (!str) return []
  const parts = str.split(/\s*(?:\||;|；|\n)\s*/).filter(Boolean)
  const items = parts.length >= 2 ? parts : str.split(/[,，]\s*(?=[^,，:：]+[:：])/).filter(Boolean)
  const chips: { label: string; value: string }[] = []
  for (const p of items) {
    const match = p.match(/^([^:：]{1,36})[:：]\s*(.+)$/)
    if (match) {
      chips.push({
        label: match[1].replace(/_/g, ' ').trim(),
        value: match[2].trim(),
      })
    }
  }
  return chips.slice(0, 8)
}

interface MathVerification {
  valid?: boolean
  verified_equations?: string[]
  invalid_equations?: string[]
  comment?: string
}

interface MarketingInsight {
  topic: any
  channel?: any
  extracted_metrics: any
  attribution_analysis: any
  action_recommendation: any
  priority?: any
  math_verification?: MathVerification
  status?: string
  feedback?: string
}

interface AuditHistoryRecord {
  id: string
  fileName: string
  timestamp: string
  reviseCount: number
  elapsedSec: number
  insights: MarketingInsight[]
}

type NavTab = 'audit' | 'benchmarks' | 'history' | 'config'
type AgentStage = 'idle' | 'parse_pdf' | 'generate' | 'verify' | 'revise' | 'finalize' | 'complete'

const HISTORY_STORAGE_KEY = 'marketpulse_vl_audit_history_v1'

const STAGE_ORDER: Record<AgentStage, number> = {
  idle: 0,
  parse_pdf: 1,
  generate: 2,
  verify: 3,
  revise: 4,
  finalize: 5,
  complete: 6,
}

const STAGE_META: Record<AgentStage, { title: string; desc: string }> = {
  idle: { title: '就绪', desc: '上传营销报告 PDF 开始智能审计' },
  parse_pdf: {
    title: 'PDF 图表光栅化解析中',
    desc: '正在将报表中的双轴柱状图、漏斗图与财务表格转为高清图像...',
  },
  generate: {
    title: '多模态 KPI 提取与归因',
    desc: 'Qwen2.5-VL-7B (营销 LoRA) 正在视觉读图并生成结构化中文洞察...',
  },
  verify: {
    title: 'SymPy 验算与防幻觉视觉复核',
    desc: '正在校验 ROAS/CAC/转化率算式，并逐项核对原图杜绝编造数字...',
  },
  revise: {
    title: 'Self-Reflexion 自我反思修订',
    desc: 'Reviser Agent 正在结合视觉反馈与算式误差进行定向改写...',
  },
  finalize: {
    title: '生成高管决策看板',
    desc: '正在汇总已验证的营销洞察与量化行动计划...',
  },
  complete: { title: '审计完成', desc: '全部营销洞察已通过多轮校验' },
}

const CHANNEL_BENCHMARKS = [
  {
    channel: 'Paid Search (SEM 信息搜索)',
    roas: '3.5x – 5.0x',
    cac: '$30 – $55',
    ctr: '3.0% – 6.0%',
    cvr: '4.0% – 8.0%',
    focus: '高意图非品牌词扩量、否词清洗与着陆页相关性优化',
  },
  {
    channel: 'Paid Social (TikTok / Meta)',
    roas: '2.0x – 3.5x',
    cac: '$45 – $85',
    ctr: '1.2% – 2.5%',
    cvr: '1.5% – 3.5%',
    focus: '严防 4–6 周素材疲劳，高频轮换 UGC 短视频与 DCO 动态创意',
  },
  {
    channel: 'Email / CRM 生命周期营销',
    roas: '5.0x – 8.0x',
    cac: '$15 – $30',
    ctr: '2.5% – 5.0%',
    cvr: '5.0% – 12.0%',
    focus: '试用期自动触达、流失召回分层激励与高价值人群复购',
  },
  {
    channel: 'Affiliate & Influencer 达人分销',
    roas: '2.8x – 4.2x',
    cac: '$40 – $70',
    ctr: '1.8% – 3.5%',
    cvr: '2.5% – 5.0%',
    focus: '淘汰低转化腰部达人，改为 CPA/CPS 阶梯佣金结算',
  },
]

function getPriorityStyle(priority?: any) {
  const p = safeText(priority).toUpperCase()
  if (p.includes('P0') || p.includes('URGENT')) {
    return {
      badge: 'bg-rose-500/10 text-rose-700 ring-1 ring-rose-500/30',
      bar: 'from-rose-500 to-orange-500',
      label: p || 'P0_URGENT',
    }
  }
  if (p.includes('P1') || p.includes('HIGH')) {
    return {
      badge: 'bg-amber-500/10 text-amber-700 ring-1 ring-amber-500/30',
      bar: 'from-amber-500 to-orange-400',
      label: p || 'P1_HIGH',
    }
  }
  return {
    badge: 'bg-emerald-500/10 text-emerald-700 ring-1 ring-emerald-500/30',
    bar: 'from-emerald-500 to-teal-500',
    label: p || 'P2_MEDIUM',
  }
}

const PipelinePill = ({
  index,
  label,
  active,
  completed,
}: {
  index: number
  label: string
  active: boolean
  completed: boolean
}) => (
  <div
    className={cn(
      'flex items-center space-x-2 px-3 py-1.5 rounded-full text-xs font-medium transition-all duration-300',
      active
        ? 'bg-slate-900 text-white shadow-sm'
        : completed
          ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200'
          : 'bg-slate-100 text-slate-400'
    )}
  >
    <span
      className={cn(
        'w-4 h-4 rounded-full flex items-center justify-center text-[10px] font-bold',
        active
          ? 'bg-orange-500 text-white animate-pulse'
          : completed
            ? 'bg-emerald-500 text-white'
            : 'bg-slate-200 text-slate-500'
      )}
    >
      {completed ? '✓' : index}
    </span>
    <span>{label}</span>
  </div>
)

function App() {
  const [activeTab, setActiveTab] = useState<NavTab>('audit')
  const [file, setFile] = useState<File | null>(null)
  const [currentReportName, setCurrentReportName] = useState<string>('')
  const [uploading, setUploading] = useState(false)
  const [analyzing, setAnalyzing] = useState(false)
  const [insights, setInsights] = useState<MarketingInsight[]>([])
  const [error, setError] = useState<string | null>(null)
  const [filePath, setFilePath] = useState<string | null>(null)
  const [numInsights, setNumInsights] = useState<number>(1)
  const [stage, setStage] = useState<AgentStage>('idle')
  const [reviseCount, setReviseCount] = useState<number>(0)
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null)
  const [elapsedSec, setElapsedSec] = useState<number>(0)
  const [dragOver, setDragOver] = useState<boolean>(false)
  const [historyList, setHistoryList] = useState<AuditHistoryRecord[]>([])

  const fileInputRef = useRef<HTMLInputElement>(null)
  const elapsedRef = useRef<number>(0)
  const reviseRef = useRef<number>(0)

  // Load history from localStorage on mount
  useEffect(() => {
    try {
      const saved = localStorage.getItem(HISTORY_STORAGE_KEY)
      if (saved) setHistoryList(JSON.parse(saved))
    } catch {
      console.warn('Failed to load audit history from localStorage')
    }
  }, [])

  const saveHistoryRecord = (record: AuditHistoryRecord) => {
    setHistoryList((prev) => {
      const next = [record, ...prev].slice(0, 20)
      try {
        localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(next))
      } catch {
        console.warn('Failed to persist history')
      }
      return next
    })
  }

  const deleteHistoryRecord = (id: string) => {
    setHistoryList((prev) => {
      const next = prev.filter((r) => r.id !== id)
      localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(next))
      return next
    })
  }

  useEffect(() => {
    if (!analyzing) return
    setElapsedSec(0)
    elapsedRef.current = 0
    const timer = setInterval(() => {
      setElapsedSec((s) => {
        elapsedRef.current = s + 1
        return s + 1
      })
    }, 1000)
    return () => clearInterval(timer)
  }, [analyzing])

  const formatTimer = (sec: number) => {
    const m = String(Math.floor(sec / 60)).padStart(2, '0')
    const s = String(sec % 60).padStart(2, '0')
    return `${m}:${s}`
  }

  const resetAuditWorkspace = () => {
    setActiveTab('audit')
    setFile(null)
    setCurrentReportName('')
    setInsights([])
    setStage('idle')
    setFilePath(null)
    setError(null)
    setReviseCount(0)
    reviseRef.current = 0
  }

  const selectPdfFile = (f: File) => {
    if (!f.name.toLowerCase().endsWith('.pdf')) {
      setError('请上传有效的 .pdf 格式营销报告文件。')
      return
    }
    setFile(f)
    setCurrentReportName(f.name)
    setError(null)
    setInsights([])
    setFilePath(null)
    setStage('idle')
    setReviseCount(0)
    reviseRef.current = 0
  }

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      selectPdfFile(e.target.files[0])
    }
  }

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragOver(false)
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      selectPdfFile(e.dataTransfer.files[0])
    }
  }

  const handleUpload = async () => {
    if (!file) return
    setUploading(true)
    setError(null)
    const formData = new FormData()
    formData.append('file', file)

    try {
      const res = await axios.post('/api/upload', formData)
      setFilePath(res.data.path)
    } catch (err) {
      setError('PDF 上传失败，请确认 FastAPI 后端正在 8000 端口运行。')
      console.error(err)
    } finally {
      setUploading(false)
    }
  }

  const handleAnalyzeStream = async () => {
    if (!filePath) return
    setAnalyzing(true)
    setInsights([])
    setError(null)
    setStage('parse_pdf')
    setReviseCount(0)
    reviseRef.current = 0

    try {
      const response = await fetch('/api/analyze/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          pdf_path: filePath,
          num_insights: numInsights,
        }),
      })

      if (!response.ok || !response.body) {
        throw new Error(`流式请求失败 (HTTP ${response.status})`)
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const events = buffer.split('\n\n')
        buffer = events.pop() || ''

        for (const rawEvent of events) {
          const dataLine = rawEvent.split('\n').find((line) => line.startsWith('data:'))
          if (!dataLine) continue
          const payloadStr = dataLine.replace(/^data:\s*/, '').trim()
          if (!payloadStr) continue

          try {
            const payload = JSON.parse(payloadStr)
            const nextStage = payload.stage as AgentStage
            if (nextStage) {
              setStage(nextStage)
              if (nextStage === 'revise') {
                reviseRef.current += 1
                setReviseCount(reviseRef.current)
              }
            }
            if (nextStage === 'complete' && Array.isArray(payload.insights)) {
              setInsights(payload.insights)
              saveHistoryRecord({
                id: String(Date.now()),
                fileName: file?.name || currentReportName || '营销审计报告.pdf',
                timestamp: new Date().toLocaleString('zh-CN', { hour12: false }),
                reviseCount: reviseRef.current,
                elapsedSec: elapsedRef.current,
                insights: payload.insights,
              })
            }
          } catch (parseErr) {
            console.warn('Ignored SSE chunk:', payloadStr, parseErr)
          }
        }
      }
    } catch (err: any) {
      setError(err?.message || '流式分析失败，请检查后端日志后重试。')
      console.error(err)
      setStage('idle')
    } finally {
      setAnalyzing(false)
    }
  }

  const handleCopyInsight = async (item: MarketingInsight, idx: number) => {
    const text = [
      `[${safeText(item.priority) || 'INSIGHT'}] ${safeText(item.topic)} (${safeText(item.channel) || '跨渠道'})`,
      `核心指标：${safeText(item.extracted_metrics)}`,
      `归因诊断：${safeText(item.attribution_analysis)}`,
      `行动建议：${safeText(item.action_recommendation)}`,
    ].join('\n')
    try {
      await navigator.clipboard.writeText(text)
      setCopiedIdx(idx)
      setTimeout(() => setCopiedIdx(null), 1800)
    } catch {
      console.error('Clipboard write failed')
    }
  }

  const handleExportMarkdown = () => {
    if (!insights.length) return
    const md = [
      `# MarketPulse-VL 营销审计报告`,
      `来源文件：${currentReportName || file?.name || '营销报告.pdf'}`,
      '',
      ...insights.map((item, idx) =>
        [
          `## ${idx + 1}. [${safeText(item.priority)}] ${safeText(item.topic)}`,
          `- **渠道 / 板块**：${safeText(item.channel)}`,
          `- **SymPy 验算状态**：${item.math_verification?.valid !== false ? '通过' : '存在偏差'}`,
          `- **核心指标与算式**：${safeText(item.extracted_metrics)}`,
          `- **根因归因诊断**：${safeText(item.attribution_analysis)}`,
          `- **量化行动计划**：${safeText(item.action_recommendation)}`,
          '',
        ].join('\n')
      ),
    ].join('\n')

    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `marketpulse_audit_${Date.now()}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  const openHistoryRecord = (record: AuditHistoryRecord) => {
    setCurrentReportName(record.fileName)
    setInsights(record.insights)
    setReviseCount(record.reviseCount)
    setStage('complete')
    setError(null)
    setActiveTab('audit')
  }

  const currentRank = STAGE_ORDER[stage]
  const verifiedMathCount = insights.filter((i) => i.math_verification?.valid !== false).length
  const urgentCount = insights.filter((i) =>
    safeText(i.priority).toUpperCase().includes('P0')
  ).length

  const navItems: { id: NavTab; icon: any; label: string; badge?: number }[] = [
    { id: 'audit', icon: LayoutDashboard, label: '营销审计看板' },
    { id: 'benchmarks', icon: FileSearch, label: '渠道行业基准' },
    { id: 'history', icon: History, label: '历史审计记录', badge: historyList.length },
    { id: 'config', icon: Settings, label: '模型与 LoRA 配置' },
  ]

  return (
    <div className="flex h-screen bg-[#F8FAFC] text-slate-900 font-sans overflow-hidden">
      {/* Dark Executive Sidebar */}
      <aside className="w-[264px] bg-[#0B1120] text-slate-200 hidden md:flex flex-col border-r border-slate-800/80 flex-shrink-0">
        <div className="p-5">
          <div className="flex items-center space-x-3 mb-7 px-1">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-indigo-500 via-blue-500 to-orange-500 flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <TrendingUp className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="font-bold text-[15px] tracking-tight text-white">MarketPulse-VL</h1>
              <p className="text-[11px] text-slate-400">多模态增长分析 Agent</p>
            </div>
          </div>

          <button
            onClick={resetAuditWorkspace}
            className="w-full flex items-center justify-center space-x-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-orange-500 hover:from-indigo-500 hover:to-orange-400 text-white text-sm font-semibold shadow-md shadow-indigo-950/50 transition-all active:scale-[0.98] mb-6 cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            <span>新建营销审计</span>
          </button>

          <nav className="space-y-1">
            {navItems.map((nav) => {
              const isActive = activeTab === nav.id
              return (
                <button
                  key={nav.id}
                  onClick={() => setActiveTab(nav.id)}
                  className={cn(
                    'w-full flex items-center space-x-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors cursor-pointer text-left',
                    isActive
                      ? 'bg-white/10 text-white'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-white/5'
                  )}
                >
                  <nav.icon className={cn('w-4 h-4', isActive ? 'text-orange-400' : 'text-slate-500')} />
                  <span className="flex-1">{nav.label}</span>
                  {typeof nav.badge === 'number' && nav.badge > 0 && (
                    <span className="px-1.5 py-0.5 text-[10px] font-bold rounded-md bg-indigo-500/25 text-indigo-300">
                      {nav.badge}
                    </span>
                  )}
                  {isActive && <ChevronRight className="w-3.5 h-3.5 text-slate-400" />}
                </button>
              )
            })}
          </nav>
        </div>

        {/* Live Engine Status Panel */}
        <div className="mt-auto p-4 m-4 rounded-2xl bg-slate-900/90 border border-slate-800 space-y-2.5">
          <div className="flex items-center justify-between text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            <span>Inference Stack</span>
            <span className="flex items-center space-x-1 text-emerald-400">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
              <span>Online</span>
            </span>
          </div>
          <div className="space-y-1.5 text-xs text-slate-300">
            <div className="flex items-center justify-between">
              <span className="text-slate-500">基座模型</span>
              <span className="font-mono text-[11px] text-indigo-300">Qwen2.5-VL-7B</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500">垂域微调</span>
              <span className="font-mono text-[11px] text-orange-300">Marketing LoRA</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500">符号验算</span>
              <span className="font-mono text-[11px] text-emerald-300">SymPy Active</span>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Workspace */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="h-16 px-6 lg:px-8 bg-white/85 backdrop-blur-md border-b border-slate-200/80 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center space-x-3">
            <span className="text-sm font-bold text-slate-900">
              {activeTab === 'audit' && '多模态营销审计看板'}
              {activeTab === 'benchmarks' && '互联网营销渠道行业基准'}
              {activeTab === 'history' && '历史审计记录'}
              {activeTab === 'config' && '模型与 LoRA 推理配置'}
            </span>
            <span className="hidden sm:inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-slate-100 text-slate-600">
              <Layers className="w-3 h-3 text-indigo-600" />
              <span>LangGraph DCG · SSE 实时流</span>
            </span>
          </div>

          {activeTab === 'audit' && (
            <div className="hidden xl:flex items-center space-x-2">
              <PipelinePill
                index={1}
                label="PDF 解析"
                active={stage === 'parse_pdf'}
                completed={currentRank > STAGE_ORDER.parse_pdf}
              />
              <PipelinePill
                index={2}
                label="洞察生成"
                active={stage === 'generate'}
                completed={currentRank > STAGE_ORDER.generate}
              />
              <PipelinePill
                index={3}
                label="SymPy + 核验"
                active={stage === 'verify'}
                completed={currentRank > STAGE_ORDER.verify && stage !== 'revise'}
              />
              <PipelinePill
                index={4}
                label={reviseCount > 0 ? `反思修订 ×${reviseCount}` : '反思修订'}
                active={stage === 'revise'}
                completed={stage === 'finalize' || stage === 'complete'}
              />
            </div>
          )}
        </header>

        <main className="flex-1 overflow-y-auto">
          <div className="max-w-5xl mx-auto px-6 lg:px-8 py-10 pb-24">
            {/* TAB 1: CAMPAIGN AUDIT */}
            {activeTab === 'audit' && (
              <AnimatePresence mode="wait">
                {insights.length === 0 && !analyzing && (
                  <motion.div
                    key="upload-view"
                    initial={{ opacity: 0, y: 16 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -12 }}
                    className="max-w-2xl mx-auto pt-6 flex flex-col items-center text-center"
                  >
                    <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full bg-indigo-50 text-indigo-700 text-xs font-semibold ring-1 ring-indigo-200/80 mb-5">
                      <Sparkles className="w-3.5 h-3.5" />
                      <span>零幻觉视觉溯源 · 神经符号算式核验 · 简体中文洞察输出</span>
                    </div>

                    <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-slate-900 mb-3">
                      将营销图表一键转化为{' '}
                      <span className="bg-gradient-to-r from-indigo-600 to-orange-500 bg-clip-text text-transparent">
                        可验证的增长决策
                      </span>
                    </h2>
                    <p className="text-slate-500 text-sm sm:text-base max-w-lg mb-9 leading-relaxed">
                      上传营销结案报告、投放复盘 PPT 或转化漏斗 PDF。MarketPulse-VL 自动提取视觉 KPI、调用 SymPy 校验 ROAS/CAC 算式，并通过多轮反思输出中文归因与量化优化方案。
                    </p>

                    <div className="w-full">
                      {!file ? (
                        <div
                          onDragOver={(e) => {
                            e.preventDefault()
                            setDragOver(true)
                          }}
                          onDragLeave={() => setDragOver(false)}
                          onDrop={handleDrop}
                          onClick={() => fileInputRef.current?.click()}
                          className={cn(
                            'w-full p-8 rounded-3xl border-2 border-dashed transition-all cursor-pointer bg-white shadow-sm hover:shadow-md group',
                            dragOver
                              ? 'border-indigo-500 bg-indigo-50/40 scale-[1.01]'
                              : 'border-slate-300 hover:border-indigo-400'
                          )}
                        >
                          <div className="w-12 h-12 rounded-2xl bg-slate-100 group-hover:bg-indigo-600 text-slate-500 group-hover:text-white flex items-center justify-center mx-auto mb-4 transition-colors">
                            <Upload className="w-5 h-5" />
                          </div>
                          <p className="text-base font-semibold text-slate-800 mb-1">
                            拖拽营销报告 PDF 至此处，或点击选择文件
                          </p>
                          <p className="text-xs text-slate-400">
                            支持多页投放结案报告、双轴 ROAS 图表与转化漏斗看板（.pdf）
                          </p>
                        </div>
                      ) : (
                        <motion.div
                          initial={{ scale: 0.97, opacity: 0 }}
                          animate={{ scale: 1, opacity: 1 }}
                          className="w-full p-5 rounded-3xl bg-white border border-slate-200 shadow-lg flex flex-wrap items-center justify-between gap-4 text-left"
                        >
                          <div className="flex items-center space-x-3.5 min-w-0">
                            <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-orange-50 to-rose-50 border border-orange-200 flex items-center justify-center flex-shrink-0">
                              <FileText className="w-6 h-6 text-orange-600" />
                            </div>
                            <div className="min-w-0">
                              <p className="text-sm font-bold text-slate-900 truncate max-w-[260px]">
                                {file.name}
                              </p>
                              <p className="text-xs text-slate-500 mt-0.5">
                                {(file.size / 1024 / 1024).toFixed(2)} MB · 已就绪
                              </p>
                            </div>
                          </div>

                          <div className="flex items-center space-x-2.5">
                            <select
                              value={numInsights}
                              onChange={(e) => setNumInsights(Number(e.target.value))}
                              className="px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 text-xs font-semibold text-slate-700"
                            >
                              <option value={1}>分析前 1 页</option>
                              <option value={3}>分析前 3 页</option>
                              <option value={5}>分析前 5 页</option>
                            </select>

                            {!filePath ? (
                              <button
                                onClick={handleUpload}
                                disabled={uploading}
                                className="px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold shadow-sm transition-all disabled:opacity-50 flex items-center space-x-2 cursor-pointer"
                              >
                                {uploading ? (
                                  <>
                                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                    <span>上传中...</span>
                                  </>
                                ) : (
                                  <>
                                    <span>确认上传</span>
                                    <ArrowRight className="w-3.5 h-3.5" />
                                  </>
                                )}
                              </button>
                            ) : (
                              <button
                                onClick={handleAnalyzeStream}
                                className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-orange-500 hover:from-indigo-500 hover:to-orange-400 text-white text-xs font-semibold shadow-md shadow-indigo-200 transition-all flex items-center space-x-2 cursor-pointer"
                              >
                                <Zap className="w-3.5 h-3.5" />
                                <span>启动实时审计</span>
                              </button>
                            )}

                            <button
                              onClick={() => {
                                setFile(null)
                                setFilePath(null)
                              }}
                              className="p-2 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-xl transition-colors cursor-pointer"
                              title="移除文件"
                            >
                              ✕
                            </button>
                          </div>
                        </motion.div>
                      )}

                      <input
                        ref={fileInputRef}
                        type="file"
                        className="hidden"
                        accept=".pdf"
                        onChange={handleFileChange}
                      />
                    </div>

                    {error && (
                      <div className="mt-5 flex items-center space-x-2 text-rose-700 text-xs font-medium bg-rose-50 px-4 py-2.5 rounded-xl ring-1 ring-rose-200">
                        <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                        <span>{error}</span>
                      </div>
                    )}

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 w-full mt-10 text-left">
                      {[
                        {
                          icon: BrainCircuit,
                          title: '端到端视觉读图',
                          desc: '直接理解双轴柱线图、转化漏斗与跨栏财务表',
                        },
                        {
                          icon: Calculator,
                          title: 'SymPy 符号验算',
                          desc: '自动核对 ROAS、CAC、转化率等式并硬拦截误差',
                        },
                        {
                          icon: ShieldCheck,
                          title: 'Self-Reflexion 闭环',
                          desc: '检出视觉幻觉或浅层分析时自动打回多轮修订',
                        },
                      ].map((f) => (
                        <div
                          key={f.title}
                          className="p-4 rounded-2xl bg-white border border-slate-200/80 shadow-sm"
                        >
                          <f.icon className="w-4 h-4 text-indigo-600 mb-2" />
                          <p className="text-xs font-bold text-slate-800">{f.title}</p>
                          <p className="text-[11px] text-slate-500 mt-0.5 leading-snug">{f.desc}</p>
                        </div>
                      ))}
                    </div>
                  </motion.div>
                )}

                {analyzing && (
                  <motion.div
                    key="loading-view"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    className="max-w-xl mx-auto py-20 text-center space-y-6"
                  >
                    <div className="relative w-20 h-20 mx-auto">
                      <motion.div
                        animate={{ rotate: 360 }}
                        transition={{ duration: 1.6, repeat: Infinity, ease: 'linear' }}
                        className="w-20 h-20 rounded-full border-[3px] border-slate-200 border-t-indigo-600 border-r-orange-500"
                      />
                      <div className="absolute inset-0 flex items-center justify-center">
                        <BrainCircuit className="w-7 h-7 text-indigo-600 animate-pulse" />
                      </div>
                    </div>

                    <div className="space-y-2">
                      <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full bg-slate-900 text-white text-xs font-mono">
                        <Clock className="w-3 h-3 text-orange-400" />
                        <span>{formatTimer(elapsedSec)}</span>
                        <span className="text-slate-500">|</span>
                        <span className="text-indigo-300">{stage}</span>
                      </div>
                      <h3 className="text-xl font-bold text-slate-900">{STAGE_META[stage].title}</h3>
                      <p className="text-sm text-slate-500 max-w-md mx-auto">
                        {STAGE_META[stage].desc}
                      </p>
                      {reviseCount > 0 && (
                        <p className="text-xs font-semibold text-orange-600">
                          已触发自我反思闭环 · 第 {reviseCount} 轮定向修订
                        </p>
                      )}
                    </div>
                  </motion.div>
                )}

                {insights.length > 0 && !analyzing && (
                  <motion.div
                    key="results-view"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    className="space-y-6"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-4">
                      <div>
                        <p className="text-xs font-semibold text-indigo-600 uppercase tracking-wider">
                          高管营销审计结论
                        </p>
                        <h2 className="text-2xl font-extrabold text-slate-900 mt-0.5">
                          {currentReportName || file?.name || '营销业绩分析洞察'}
                        </h2>
                      </div>

                      <div className="flex items-center space-x-2.5">
                        <button
                          onClick={handleExportMarkdown}
                          className="px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 shadow-sm flex items-center space-x-1.5 cursor-pointer"
                        >
                          <Download className="w-3.5 h-3.5 text-indigo-600" />
                          <span>导出 Markdown</span>
                        </button>
                        {filePath && (
                          <button
                            onClick={handleAnalyzeStream}
                            className="px-3.5 py-2 rounded-xl bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 shadow-sm flex items-center space-x-1.5 cursor-pointer"
                          >
                            <RefreshCw className="w-3.5 h-3.5" />
                            <span>重新审计</span>
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3.5">
                      <div className="bg-white rounded-2xl p-4 border border-slate-200/80 shadow-sm">
                        <p className="text-[11px] font-semibold text-slate-400">提取洞察条数</p>
                        <p className="text-2xl font-extrabold text-slate-900 mt-1">{insights.length}</p>
                      </div>
                      <div className="bg-white rounded-2xl p-4 border border-slate-200/80 shadow-sm">
                        <p className="text-[11px] font-semibold text-slate-400">SymPy 验算通过率</p>
                        <p className="text-2xl font-extrabold text-emerald-600 mt-1">
                          {Math.round((verifiedMathCount / insights.length) * 100)}%
                        </p>
                      </div>
                      <div className="bg-white rounded-2xl p-4 border border-slate-200/80 shadow-sm">
                        <p className="text-[11px] font-semibold text-slate-400">P0 紧急高优项</p>
                        <p className="text-2xl font-extrabold text-rose-600 mt-1">{urgentCount}</p>
                      </div>
                      <div className="bg-white rounded-2xl p-4 border border-slate-200/80 shadow-sm">
                        <p className="text-[11px] font-semibold text-slate-400">反思修订轮数</p>
                        <p className="text-2xl font-extrabold text-indigo-600 mt-1">{reviseCount}</p>
                      </div>
                    </div>

                    <div className="space-y-5">
                      {insights.map((item, idx) => {
                        const mathOk = item.math_verification?.valid !== false
                        const pStyle = getPriorityStyle(item.priority)
                        const metricChips = parseMetricChips(item.extracted_metrics)

                        return (
                          <motion.article
                            key={idx}
                            initial={{ opacity: 0, y: 18 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ delay: idx * 0.08 }}
                            className="bg-white rounded-3xl border border-slate-200/80 shadow-sm overflow-hidden"
                          >
                            <div className={cn('h-1.5 w-full bg-gradient-to-r', pStyle.bar)} />

                            <div className="p-6 space-y-5">
                              <div className="flex items-start justify-between gap-4">
                                <div className="space-y-2">
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span
                                      className={cn(
                                        'text-[10px] px-2.5 py-0.5 rounded-full font-bold uppercase tracking-wider',
                                        pStyle.badge
                                      )}
                                    >
                                      {pStyle.label}
                                    </span>
                                    {item.channel && (
                                      <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 font-semibold">
                                        {safeText(item.channel)}
                                      </span>
                                    )}
                                    <span
                                      className={cn(
                                        'text-[11px] px-2.5 py-0.5 rounded-full font-semibold inline-flex items-center space-x-1',
                                        mathOk
                                          ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200'
                                          : 'bg-amber-50 text-amber-700 ring-1 ring-amber-200'
                                      )}
                                    >
                                      {mathOk ? (
                                        <CheckCircle2 className="w-3 h-3" />
                                      ) : (
                                        <AlertTriangle className="w-3 h-3" />
                                      )}
                                      <span>{mathOk ? 'SymPy 验算通过' : '算式待人工复核'}</span>
                                    </span>
                                  </div>
                                  <h3 className="text-lg font-bold text-slate-900 leading-snug">
                                    {safeText(item.topic)}
                                  </h3>
                                </div>

                                <button
                                  onClick={() => handleCopyInsight(item, idx)}
                                  className="px-3 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-100 flex items-center space-x-1.5 flex-shrink-0 cursor-pointer"
                                >
                                  {copiedIdx === idx ? (
                                    <>
                                      <Check className="w-3.5 h-3.5 text-emerald-600" />
                                      <span className="text-emerald-700">已复制</span>
                                    </>
                                  ) : (
                                    <>
                                      <Copy className="w-3.5 h-3.5" />
                                      <span>复制</span>
                                    </>
                                  )}
                                </button>
                              </div>

                              <div className="bg-slate-50/90 rounded-2xl p-4 border border-slate-200/70 space-y-3">
                                <div className="flex items-center space-x-2 text-[11px] font-bold text-slate-500 uppercase tracking-wider">
                                  <Calculator className="w-3.5 h-3.5 text-indigo-600" />
                                  <span>核心指标提取与算式校验</span>
                                </div>

                                {metricChips.length >= 2 ? (
                                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                                    {metricChips.map((chip, cIdx) => (
                                      <div
                                        key={cIdx}
                                        className="bg-white rounded-xl px-3 py-2 border border-slate-200/80"
                                      >
                                        <p className="text-[10px] font-semibold text-slate-400 truncate">
                                          {chip.label}
                                        </p>
                                        <p className="text-xs font-bold font-mono text-slate-800 mt-0.5 break-words">
                                          {chip.value}
                                        </p>
                                      </div>
                                    ))}
                                  </div>
                                ) : (
                                  <p className="text-xs font-mono text-slate-800 leading-relaxed">
                                    {safeText(item.extracted_metrics)}
                                  </p>
                                )}

                                {item.math_verification?.verified_equations &&
                                  item.math_verification.verified_equations.length > 0 && (
                                    <div className="flex flex-wrap gap-1.5 pt-1">
                                      {item.math_verification.verified_equations.map((eq, i) => (
                                        <span
                                          key={i}
                                          className="inline-flex items-center space-x-1 text-[11px] bg-emerald-50 text-emerald-700 px-2.5 py-0.5 rounded-lg ring-1 ring-emerald-200 font-mono"
                                        >
                                          <CheckCircle2 className="w-3 h-3" />
                                          <span>{eq}</span>
                                        </span>
                                      ))}
                                    </div>
                                  )}
                              </div>

                              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                                <div className="rounded-2xl p-4 bg-white border border-slate-200/80">
                                  <div className="flex items-center space-x-2 text-[11px] font-bold text-indigo-700 uppercase tracking-wider mb-2">
                                    <BrainCircuit className="w-3.5 h-3.5" />
                                    <span>根因归因诊断</span>
                                  </div>
                                  <p className="text-sm text-slate-700 leading-relaxed">
                                    {safeText(item.attribution_analysis)}
                                  </p>
                                </div>

                                <div className="rounded-2xl p-4 bg-gradient-to-br from-orange-50/70 to-amber-50/40 border border-orange-200/80">
                                  <div className="flex items-center space-x-2 text-[11px] font-bold text-orange-700 uppercase tracking-wider mb-2">
                                    <Target className="w-3.5 h-3.5" />
                                    <span>量化优化与行动计划</span>
                                  </div>
                                  <p className="text-sm text-slate-800 leading-relaxed font-medium">
                                    {safeText(item.action_recommendation)}
                                  </p>
                                </div>
                              </div>
                            </div>
                          </motion.article>
                        )
                      })}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            )}

            {/* TAB 2: CHANNEL BENCHMARKS */}
            {activeTab === 'benchmarks' && (
              <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="space-y-6">
                <div>
                  <h2 className="text-2xl font-extrabold text-slate-900">互联网 SaaS 与电商营销渠道行业基准</h2>
                  <p className="text-sm text-slate-500 mt-1">
                    供增长团队对照 Agent 审计结果，快速判断各投放渠道的健康水位与优化优先级。
                  </p>
                </div>

                <div className="bg-white rounded-3xl border border-slate-200/80 shadow-sm overflow-hidden">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="bg-slate-900 text-white text-xs uppercase tracking-wider">
                        <th className="py-3.5 px-5 font-semibold">营销渠道</th>
                        <th className="py-3.5 px-4 font-semibold">健康 ROAS</th>
                        <th className="py-3.5 px-4 font-semibold">参考 CAC</th>
                        <th className="py-3.5 px-4 font-semibold">参考 CTR</th>
                        <th className="py-3.5 px-4 font-semibold">参考 CVR</th>
                        <th className="py-3.5 px-5 font-semibold">核心优化抓手</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 text-sm">
                      {CHANNEL_BENCHMARKS.map((row) => (
                        <tr key={row.channel} className="hover:bg-slate-50/80 transition-colors">
                          <td className="py-4 px-5 font-bold text-slate-900">{row.channel}</td>
                          <td className="py-4 px-4 font-mono font-semibold text-emerald-700">{row.roas}</td>
                          <td className="py-4 px-4 font-mono text-slate-700">{row.cac}</td>
                          <td className="py-4 px-4 font-mono text-slate-700">{row.ctr}</td>
                          <td className="py-4 px-4 font-mono text-slate-700">{row.cvr}</td>
                          <td className="py-4 px-5 text-slate-600 text-xs leading-relaxed">{row.focus}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </motion.div>
            )}

            {/* TAB 3: RUN HISTORY (localStorage) */}
            {activeTab === 'history' && (
              <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="space-y-6">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-2xl font-extrabold text-slate-900">历史审计记录</h2>
                    <p className="text-sm text-slate-500 mt-1">
                      自动保存在本地浏览器（localStorage），点击任意记录可立即恢复完整洞察卡片。
                    </p>
                  </div>
                  {historyList.length > 0 && (
                    <button
                      onClick={() => {
                        setHistoryList([])
                        localStorage.removeItem(HISTORY_STORAGE_KEY)
                      }}
                      className="px-3.5 py-2 rounded-xl bg-rose-50 text-rose-700 text-xs font-semibold hover:bg-rose-100 cursor-pointer"
                    >
                      清空全部记录
                    </button>
                  )}
                </div>

                {historyList.length === 0 ? (
                  <div className="bg-white rounded-3xl border border-slate-200/80 p-14 text-center space-y-3">
                    <History className="w-10 h-10 text-slate-300 mx-auto" />
                    <p className="text-base font-bold text-slate-700">暂无历史审计记录</p>
                    <p className="text-xs text-slate-400">
                      在“营销审计看板”上传 PDF 并完成一次审计后，结果会自动归档到这里。
                    </p>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {historyList.map((rec) => {
                      const passCnt = rec.insights.filter((i) => i.math_verification?.valid !== false).length
                      return (
                        <div
                          key={rec.id}
                          className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-sm flex flex-wrap items-center justify-between gap-4 hover:border-indigo-300 transition-colors"
                        >
                          <div className="space-y-1 min-w-0">
                            <div className="flex items-center space-x-2.5">
                              <FileText className="w-4 h-4 text-orange-500 flex-shrink-0" />
                              <span className="font-bold text-slate-900 truncate max-w-md">
                                {rec.fileName}
                              </span>
                            </div>
                            <p className="text-xs text-slate-500">
                              审计时间：{rec.timestamp} · 洞察 {rec.insights.length} 条 · SymPy 通过 {passCnt}/{rec.insights.length} · 反思 {rec.reviseCount} 轮 · 耗时 {formatTimer(rec.elapsedSec)}
                            </p>
                          </div>

                          <div className="flex items-center space-x-2">
                            <button
                              onClick={() => openHistoryRecord(rec)}
                              className="px-3.5 py-2 rounded-xl bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 flex items-center space-x-1.5 cursor-pointer"
                            >
                              <Eye className="w-3.5 h-3.5" />
                              <span>查看报告</span>
                            </button>
                            <button
                              onClick={() => deleteHistoryRecord(rec.id)}
                              className="p-2 rounded-xl text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
                              title="删除记录"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                )}
              </motion.div>
            )}

            {/* TAB 4: MODEL & LORA CONFIG */}
            {activeTab === 'config' && (
              <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="space-y-6">
                <div>
                  <h2 className="text-2xl font-extrabold text-slate-900">模型底座与推理栈配置</h2>
                  <p className="text-sm text-slate-500 mt-1">
                    当前私有化部署的 MarketPulse-VL 核心算法参数与默认审计偏好设置。
                  </p>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                  <div className="bg-white rounded-3xl border border-slate-200/80 p-6 shadow-sm space-y-4">
                    <div className="flex items-center space-x-2 text-sm font-bold text-slate-900">
                      <Cpu className="w-4 h-4 text-indigo-600" />
                      <span>多模态模型与 LoRA 参数</span>
                    </div>
                    <div className="space-y-2.5 text-xs">
                      {[
                        ['基座视觉模型', 'Qwen2.5-VL-7B-Instruct (BF16)'],
                        ['LoRA 低秩配置', 'r = 8, alpha = 16, dropout = 0.05'],
                        ['注入投影层', 'q_proj, k_proj, v_proj, o_proj'],
                        ['可训练参数量', '5,046,272 (0.0608% of 8.29B)'],
                        ['动态视觉分辨率', 'min 256×28² — max 1280×28²'],
                        ['垂域 SFT 数据集', '1,492 条严格过滤商业营销图表'],
                      ].map(([k, v]) => (
                        <div key={k} className="flex items-center justify-between py-1.5 border-b border-slate-100">
                          <span className="text-slate-500">{k}</span>
                          <span className="font-mono font-semibold text-slate-800">{v}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="bg-white rounded-3xl border border-slate-200/80 p-6 shadow-sm space-y-5">
                    <div className="flex items-center space-x-2 text-sm font-bold text-slate-900">
                      <ShieldCheck className="w-4 h-4 text-orange-600" />
                      <span>Agent 闭环与前端偏好</span>
                    </div>
                    <div className="space-y-2.5 text-xs">
                      {[
                        ['工作流编排引擎', 'LangGraph DCG (astream_events v2)'],
                        ['最大反思熔断轮数', 'MAX_ITERATIONS = 3'],
                        ['SymPy 符号容差', '1.5% 财务四舍五入相对容差'],
                        ['视觉幻觉拦截', 'hallucinated_numbers 硬拦截开启'],
                      ].map(([k, v]) => (
                        <div key={k} className="flex items-center justify-between py-1.5 border-b border-slate-100">
                          <span className="text-slate-500">{k}</span>
                          <span className="font-mono font-semibold text-slate-800">{v}</span>
                        </div>
                      ))}
                    </div>

                    <div className="pt-2">
                      <label className="block text-xs font-bold text-slate-700 mb-2">
                        默认每次分析 PDF 页数
                      </label>
                      <div className="flex space-x-2">
                        {[1, 3, 5].map((n) => (
                          <button
                            key={n}
                            onClick={() => setNumInsights(n)}
                            className={cn(
                              'px-4 py-2 rounded-xl text-xs font-semibold border transition-colors cursor-pointer',
                              numInsights === n
                                ? 'bg-slate-900 text-white border-slate-900'
                                : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                            )}
                          >
                            前 {n} 页
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              </motion.div>
            )}
          </div>
        </main>
      </div>
    </div>
  )
}

export default App