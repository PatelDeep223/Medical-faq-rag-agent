'use client'

import { useRef } from 'react'
import Image from 'next/image'
import FloatingChatWidget, { FloatingChatWidgetRef } from '@/components/FloatingChatWidget'
import AvailabilityChecker from '@/components/AvailabilityChecker'
import { TimeSlot } from '@/lib/api'
import {
  CalendarCheck,
  MessageSquare,
  ShieldCheck,
  Database,
  Sparkles,
  ArrowRight,
  Github,
  Search,
  BrainCircuit,
  Webhook,
  Gauge,
  CheckCircle2,
  Quote,
  Zap,
  Code2,
} from 'lucide-react'

/* ---------- content data ---------- */

const STATS = [
  { value: '80', label: 'Unit tests passing' },
  { value: '6', label: 'Conversation states' },
  { value: '<2s', label: 'Avg. response time' },
  { value: '99.9%', label: 'Graceful fallbacks' },
]

const FEATURES = [
  {
    icon: BrainCircuit,
    title: 'GPT-4 Conversational Agent',
    desc: 'Natural, empathetic dialogue with intent detection across scheduling, FAQs, cancellations and reschedules.',
  },
  {
    icon: CalendarCheck,
    title: 'Live Calendly Integration',
    desc: 'Fetches real availability and creates bookings via the Calendly API — with a mock client for offline dev.',
  },
  {
    icon: Search,
    title: 'RAG-Powered FAQ Engine',
    desc: 'ChromaDB vector search answers insurance, pricing and policy questions mid-conversation, then resumes booking.',
  },
  {
    icon: ShieldCheck,
    title: 'JWT Auth & Rate Limiting',
    desc: 'Token-based API security with a sliding-window rate limiter that shields the LLM from abuse.',
  },
  {
    icon: Database,
    title: 'Redis Sessions + Migrations',
    desc: 'Conversation state survives restarts via Redis; schema evolves safely through Alembic migrations.',
  },
  {
    icon: Webhook,
    title: 'Webhook Sync',
    desc: 'Calendly webhooks confirm bookings in real time, with polling fallback so the UI never goes stale.',
  },
]

const FLOW = [
  { step: '01', title: 'Greeting', desc: 'Reva welcomes the patient and detects intent.' },
  { step: '02', title: 'Collect reason', desc: 'Understands appointment type & urgency.' },
  { step: '03', title: 'Check availability', desc: 'Pulls live Calendly slots for the chosen date.' },
  { step: '04', title: 'Confirm slot', desc: 'Patient picks a time; Reva gathers contact info.' },
  { step: '05', title: 'Booked', desc: 'Booking created, webhook confirms, email sent.' },
]

const STACK = [
  'FastAPI', 'Python 3.10+', 'OpenAI GPT-4', 'ChromaDB', 'Calendly API',
  'Redis', 'MySQL', 'Alembic', 'JWT', 'Docker', 'Next.js 14', 'TypeScript', 'Tailwind CSS',
]

/* ---------- brand bits ---------- */

function Wordmark({ dark = false }: { dark?: boolean }) {
  return (
    <span
      className={`font-bold tracking-[-0.03em] ${dark ? 'text-white' : 'text-slate-900'}`}
    >
      Reva<span className="text-accent-500">.</span>
    </span>
  )
}

function Lockup({ dark = false }: { dark?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <Image src="/logo.png" alt="Reva" width={36} height={36} className="rounded-xl" priority />
      <div className="leading-none">
        <Wordmark dark={dark} />
        <div
          className={`mt-0.5 text-[9px] font-semibold uppercase tracking-[0.18em] ${
            dark ? 'text-slate-400' : 'text-slate-400'
          }`}
        >
          AI Front Desk
        </div>
      </div>
    </div>
  )
}

/* ---------- sections ---------- */

function Nav() {
  return (
    <nav className="fixed top-0 inset-x-0 z-40 glass-card border-b border-slate-200/70">
      <div className="container mx-auto px-6 h-16 flex items-center justify-between">
        <Lockup />
        <div className="hidden md:flex items-center gap-7 text-sm font-medium text-slate-600">
          <a href="#features" className="hover:text-primary-700 transition-colors">Features</a>
          <a href="#flow" className="hover:text-primary-700 transition-colors">How it works</a>
          <a href="#stack" className="hover:text-primary-700 transition-colors">Tech stack</a>
          <a href="#demo" className="hover:text-primary-700 transition-colors">Live demo</a>
        </div>
        <a
          href="#demo"
          className="inline-flex items-center gap-1.5 bg-ink hover:bg-slate-800 text-white text-sm font-semibold px-4 py-2 rounded-lg transition-colors"
        >
          Try it <ArrowRight size={15} />
        </a>
      </div>
    </nav>
  )
}

function Hero() {
  return (
    <section className="relative overflow-hidden pt-32 pb-20 grid-bg">
      {/* blobs */}
      <div className="pointer-events-none absolute -top-24 -left-24 w-96 h-96 bg-primary-200/50 rounded-full blur-3xl animate-blob" />
      <div className="pointer-events-none absolute top-20 -right-24 w-96 h-96 bg-primary-300/40 rounded-full blur-3xl animate-blob" style={{ animationDelay: '4s' }} />

      <div className="container mx-auto px-6 relative">
        <div className="max-w-3xl mx-auto text-center section-fade">
          <div className="flex justify-center">
            <Image
              src="/logo.png"
              alt="Reva — AI Front Desk"
              width={92}
              height={92}
              priority
              className="rounded-2xl shadow-xl shadow-primary-600/25 animate-float"
            />
          </div>

          <span className="mt-7 inline-flex items-center gap-2 text-sm font-medium text-primary-700 bg-white border border-primary-200 px-4 py-1.5 rounded-full shadow-sm">
            <Sparkles size={15} /> AI Agent · Full-Stack · Production-Ready
          </span>

          <h1 className="mt-6 text-4xl sm:text-6xl font-extrabold tracking-tight text-slate-900 leading-[1.08]">
            Meet Reva - the <span className="gradient-text">AI front desk</span> that books appointments end-to-end
          </h1>

          <p className="mt-6 text-lg text-slate-600 leading-relaxed max-w-2xl mx-auto">
            Reva handles the entire patient journey in plain language — checking live
            availability, answering FAQs with RAG, and confirming bookings through Calendly.
            Built with FastAPI, GPT-4, and a Next.js front end.
          </p>

          <div className="mt-9 flex flex-col sm:flex-row items-center justify-center gap-3">
            <a
              href="#demo"
              className="inline-flex items-center gap-2 bg-gradient-to-r from-primary-500 to-primary-700 hover:opacity-95 text-white font-semibold px-7 py-3.5 rounded-xl shadow-lg shadow-primary-600/25 transition-all hover:scale-[1.03]"
            >
              <MessageSquare size={18} /> Launch the live demo
            </a>
            <a
              href="#features"
              className="inline-flex items-center gap-2 bg-white border border-slate-300 hover:border-slate-400 text-slate-700 font-semibold px-7 py-3.5 rounded-xl transition-colors"
            >
              <Code2 size={18} /> Explore the build
            </a>
          </div>

          <p className="mt-5 text-sm text-slate-500 flex items-center justify-center gap-2">
            <CheckCircle2 size={15} className="text-primary-600" />
            Chat with Reva in the bottom-right corner — she&apos;s connected to a live backend.
          </p>
        </div>

        {/* stat strip */}
        <div className="mt-16 max-w-4xl mx-auto grid grid-cols-2 md:grid-cols-4 gap-4 section-fade" style={{ animationDelay: '0.15s' }}>
          {STATS.map((s) => (
            <div key={s.label} className="bg-white rounded-2xl border border-slate-200 p-5 text-center shadow-sm">
              <div className="text-3xl font-extrabold gradient-text">{s.value}</div>
              <div className="mt-1 text-xs font-medium text-slate-500">{s.label}</div>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

function Features() {
  return (
    <section id="features" className="py-24 bg-slate-50 border-y border-slate-200">
      <div className="container mx-auto px-6">
        <div className="max-w-2xl mx-auto text-center">
          <span className="text-sm font-bold uppercase tracking-wider text-primary-600">Capabilities</span>
          <h2 className="mt-3 text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
            Engineered like a real product, not a prototype
          </h2>
          <p className="mt-4 text-slate-600">
            Every layer — from the LLM orchestration to infrastructure — was designed for
            reliability, security, and graceful degradation.
          </p>
        </div>

        <div className="mt-14 grid sm:grid-cols-2 lg:grid-cols-3 gap-6">
          {FEATURES.map((f) => (
            <div
              key={f.title}
              className="group bg-white rounded-2xl border border-slate-200 p-7 hover:shadow-xl hover:-translate-y-1 transition-all duration-300"
            >
              <div className="w-12 h-12 rounded-xl flex items-center justify-center text-primary-600 bg-primary-50">
                <f.icon size={24} />
              </div>
              <h3 className="mt-5 text-lg font-bold text-slate-900">{f.title}</h3>
              <p className="mt-2 text-sm text-slate-600 leading-relaxed">{f.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

function Flow() {
  return (
    <section id="flow" className="py-24">
      <div className="container mx-auto px-6">
        <div className="max-w-2xl mx-auto text-center">
          <span className="text-sm font-bold uppercase tracking-wider text-accent-600">The conversation</span>
          <h2 className="mt-3 text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
            A guided five-step booking flow
          </h2>
          <p className="mt-4 text-slate-600">
            Reva tracks a finite-state conversation — and can detour to answer an FAQ at any
            point, then return exactly where it left off.
          </p>
        </div>

        <div className="mt-14 grid md:grid-cols-5 gap-5">
          {FLOW.map((f, i) => (
            <div key={f.step} className="relative">
              <div className="bg-white rounded-2xl border border-slate-200 p-6 h-full hover:border-primary-300 transition-colors">
                <div className="text-sm font-extrabold text-primary-600">{f.step}</div>
                <h3 className="mt-2 font-bold text-slate-900">{f.title}</h3>
                <p className="mt-1.5 text-sm text-slate-600">{f.desc}</p>
              </div>
              {i < FLOW.length - 1 && (
                <ArrowRight
                  size={20}
                  className="hidden md:block absolute top-1/2 -right-3.5 -translate-y-1/2 text-slate-300 z-10"
                />
              )}
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

function Stack() {
  return (
    <section id="stack" className="py-24 bg-ink text-white relative overflow-hidden">
      <div className="pointer-events-none absolute -bottom-32 left-1/2 -translate-x-1/2 w-[40rem] h-[40rem] bg-primary-600/20 rounded-full blur-3xl" />
      <div className="container mx-auto px-6 relative">
        <div className="grid lg:grid-cols-2 gap-14 items-center">
          <div>
            <span className="text-sm font-bold uppercase tracking-wider text-accent-400">Architecture</span>
            <h2 className="mt-3 text-3xl sm:text-4xl font-extrabold tracking-tight">
              A modular stack built to scale
            </h2>
            <p className="mt-4 text-slate-300 leading-relaxed">
              The backend splits cleanly into an agent layer, an API/integration layer, a RAG
              layer, and infrastructure. Mock fallbacks for Calendly, Redis, and MySQL mean the
              system runs anywhere — from a laptop to a Docker cluster.
            </p>

            <div className="mt-7 space-y-3">
              {[
                { icon: Zap, text: 'Async FastAPI with lifespan-managed resources' },
                { icon: Gauge, text: 'Sliding-window rate limiting per authenticated user' },
                { icon: ShieldCheck, text: 'JWT auth, structured JSON logging, 80 unit tests' },
              ].map((row) => (
                <div key={row.text} className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-lg bg-white/10 flex items-center justify-center flex-shrink-0">
                    <row.icon size={18} className="text-accent-400" />
                  </div>
                  <span className="text-sm text-slate-200">{row.text}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white/5 border border-white/10 rounded-2xl p-8 backdrop-blur">
            <div className="text-sm font-semibold text-slate-400 mb-4">Built with</div>
            <div className="flex flex-wrap gap-2.5">
              {STACK.map((t) => (
                <span
                  key={t}
                  className="text-sm font-medium bg-white/10 border border-white/10 px-3.5 py-1.5 rounded-lg hover:bg-white/20 transition-colors"
                >
                  {t}
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

function CaseNote() {
  return (
    <section className="py-24 bg-slate-50 border-y border-slate-200">
      <div className="container mx-auto px-6">
        <div className="max-w-3xl mx-auto bg-white rounded-3xl border border-slate-200 p-10 shadow-sm">
          <Quote size={32} className="text-primary-300" />
          <p className="mt-4 text-xl text-slate-800 font-medium leading-relaxed">
            &ldquo;The brief was to turn appointment scheduling into a conversation. Reva is the
            result — a full-stack AI front desk that understands context, recovers from errors,
            and ships with auth, tests, and Docker — the kind of system a clinic could put in
            front of real patients.&rdquo;
          </p>
          <div className="mt-6 flex items-center gap-3">
            <div className="w-11 h-11 rounded-full bg-gradient-to-br from-primary-400 to-primary-600 flex items-center justify-center text-white font-bold">
              PK
            </div>
            <div>
              <div className="font-bold text-slate-900">Project deliverable</div>
              <div className="text-sm text-slate-500">Full-stack AI engineering · FastAPI + Next.js</div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

function Demo({ onSlotSelect }: { onSlotSelect: (s: TimeSlot) => void }) {
  return (
    <section id="demo" className="py-24">
      <div className="container mx-auto px-6">
        <div className="max-w-2xl mx-auto text-center">
          <span className="text-sm font-bold uppercase tracking-wider text-primary-600">Live demo</span>
          <h2 className="mt-3 text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
            Check real availability — or just chat with Reva
          </h2>
          <p className="mt-4 text-slate-600">
            Pick a date below to query live slots, or open Reva in the bottom-right corner and
            book entirely through conversation.
          </p>
        </div>

        <div className="mt-12 max-w-2xl mx-auto">
          <AvailabilityChecker onSlotSelect={onSlotSelect} />
        </div>
      </div>
    </section>
  )
}

function Footer() {
  return (
    <footer className="bg-ink text-slate-400 py-12">
      <div className="container mx-auto px-6">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
          <Lockup dark />
          <p className="text-sm">Reva — AI Front Desk for clinics.</p>
          <div className="flex items-center gap-4">
            <a href="#features" className="text-sm hover:text-white transition-colors">Features</a>
            <Github size={18} className="hover:text-white transition-colors cursor-pointer" />
          </div>
        </div>
        <div className="mt-8 pt-6 border-t border-white/10 text-center text-xs text-slate-500">
          © {new Date().getFullYear()} Reva. Built with FastAPI, GPT-4 &amp; Next.js.
        </div>
      </div>
    </footer>
  )
}

/* ---------- page ---------- */

export default function Home() {
  const chatWidgetRef = useRef<FloatingChatWidgetRef>(null)

  const handleSlotSelect = (slot: TimeSlot) => {
    chatWidgetRef.current?.sendMessage(slot.display_text)
  }

  return (
    <main className="bg-white text-slate-900">
      <Nav />
      <Hero />
      <Features />
      <Flow />
      <Stack />
      <CaseNote />
      <Demo onSlotSelect={handleSlotSelect} />
      <Footer />
      <FloatingChatWidget ref={chatWidgetRef} />
    </main>
  )
}
