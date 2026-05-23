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
  Stethoscope,
  Heart,
  Baby,
  Activity,
  FlaskConical,
  Syringe,
  Video,
  Phone,
  MapPin,
  Clock,
  Star,
  ArrowRight,
  CheckCircle2,
  Sparkles,
} from 'lucide-react'

/* ---------- content data ---------- */

const TRUST_BADGES = [
  { icon: CalendarCheck, label: 'Same-day appointments' },
  { icon: Video, label: 'Telehealth available' },
  { icon: ShieldCheck, label: 'Most insurance accepted' },
  { icon: Clock, label: 'Open 7 days a week' },
]

const SERVICES = [
  {
    icon: Stethoscope,
    title: 'Primary Care',
    desc: 'Annual physicals, preventive screenings, and ongoing care for everyday health concerns.',
  },
  {
    icon: Baby,
    title: 'Pediatrics',
    desc: 'Compassionate care for newborns, children, and adolescents — from check-ups to immunizations.',
  },
  {
    icon: Heart,
    title: 'Women’s Health',
    desc: 'Wellness exams, family planning, and personalized care across every stage of life.',
  },
  {
    icon: Video,
    title: 'Telehealth Visits',
    desc: 'Secure video consultations from home, with prescriptions sent to your pharmacy.',
  },
  {
    icon: FlaskConical,
    title: 'Lab & Diagnostics',
    desc: 'On-site bloodwork, rapid testing, and same-day results for many common panels.',
  },
  {
    icon: Syringe,
    title: 'Vaccinations',
    desc: 'Flu shots, travel vaccines, and routine immunizations for adults and children.',
  },
]

const STEPS = [
  { step: '1', title: 'Tell us why you’re visiting', desc: 'Share your symptoms or reason for the visit — in your own words.' },
  { step: '2', title: 'Pick a time that works', desc: 'See real-time openings and choose a slot that fits your schedule.' },
  { step: '3', title: 'Confirm your details', desc: 'A quick confirmation by email or SMS — no phone tag required.' },
  { step: '4', title: 'See your provider', desc: 'Arrive at the clinic or join your telehealth visit when it’s time.' },
]

const DOCTORS = [
  {
    name: 'Dr. Sarah Chen, MD',
    role: 'Family Medicine',
    bio: 'Board-certified in family medicine with 12 years of experience caring for patients of all ages.',
    initials: 'SC',
  },
  {
    name: 'Dr. Marcus Patel, MD',
    role: 'Internal Medicine',
    bio: 'Focuses on preventive care, chronic disease management, and patient-centered communication.',
    initials: 'MP',
  },
  {
    name: 'Dr. Priya Singh, MD',
    role: 'Pediatrics',
    bio: 'Helps families navigate every stage of childhood with warmth and evidence-based care.',
    initials: 'PS',
  },
]

const INSURANCE = [
  'Aetna', 'Blue Cross Blue Shield', 'Cigna', 'United Healthcare',
  'Humana', 'Kaiser Permanente', 'Medicare', 'Medicaid',
]

const TESTIMONIALS = [
  {
    quote:
      'Booking was effortless — I asked a few questions, picked a time, and was seen the same day. The whole team was kind and unhurried.',
    name: 'Amelia R.',
    detail: 'Patient since 2023',
  },
  {
    quote:
      'My pediatrician actually listens. The online booking made our family’s annual check-ups so much easier to schedule around school.',
    name: 'Jordan M.',
    detail: 'Parent of two',
  },
  {
    quote:
      'I switched here from a larger network and the difference is night and day. Telehealth visits are smooth and I get prescriptions same-day.',
    name: 'Daniel K.',
    detail: 'Patient since 2024',
  },
]

const HOURS = [
  { day: 'Monday – Friday', time: '8:00 AM – 7:00 PM' },
  { day: 'Saturday', time: '9:00 AM – 4:00 PM' },
  { day: 'Sunday', time: '10:00 AM – 2:00 PM' },
]

/* ---------- brand bits ---------- */

function Wordmark({ dark = false }: { dark?: boolean }) {
  return (
    <span className={`font-bold tracking-[-0.03em] ${dark ? 'text-white' : 'text-slate-900'}`}>
      Reva<span className="text-accent-500">.</span>
    </span>
  )
}

function Lockup({ dark = false }: { dark?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <Image src="/logo.png" alt="Reva Health" width={36} height={36} className="rounded-xl" priority />
      <div className="leading-none">
        <Wordmark dark={dark} />
        <div className={`mt-0.5 text-[9px] font-semibold uppercase tracking-[0.18em] ${dark ? 'text-slate-400' : 'text-slate-500'}`}>
          Health Clinic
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
          <a href="#services" className="hover:text-primary-700 transition-colors">Services</a>
          <a href="#doctors" className="hover:text-primary-700 transition-colors">Our Doctors</a>
          <a href="#insurance" className="hover:text-primary-700 transition-colors">Insurance</a>
          <a href="#visit" className="hover:text-primary-700 transition-colors">Visit Us</a>
        </div>
        <div className="flex items-center gap-3">
          <a href="tel:+15551234567" className="hidden sm:inline-flex items-center gap-1.5 text-sm font-medium text-slate-700 hover:text-primary-700 transition-colors">
            <Phone size={15} /> (555) 123-4567
          </a>
          <a
            href="#book"
            className="inline-flex items-center gap-1.5 reva-gradient hover:opacity-95 text-white text-sm font-semibold px-4 py-2 rounded-lg transition-opacity"
          >
            Book appointment <ArrowRight size={15} />
          </a>
        </div>
      </div>
    </nav>
  )
}

function Hero() {
  return (
    <section className="relative overflow-hidden pt-32 pb-20">
      <div className="pointer-events-none absolute -top-24 -left-24 w-96 h-96 bg-primary-200/40 rounded-full blur-3xl animate-blob" />
      <div className="pointer-events-none absolute top-20 -right-24 w-96 h-96 bg-primary-300/30 rounded-full blur-3xl animate-blob" style={{ animationDelay: '4s' }} />

      <div className="container mx-auto px-6 relative">
        <div className="grid lg:grid-cols-2 gap-14 items-center">
          <div className="section-fade">
            <span className="inline-flex items-center gap-2 text-sm font-medium text-primary-700 bg-primary-50 border border-primary-100 px-3.5 py-1.5 rounded-full">
              <Sparkles size={14} /> Accepting new patients
            </span>

            <h1 className="mt-6 text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight text-slate-900 leading-[1.08]">
              Compassionate care, <span className="gradient-text">simply scheduled</span>
            </h1>

            <p className="mt-6 text-lg text-slate-600 leading-relaxed max-w-xl">
              Book a same-day appointment with a trusted clinician in minutes —
              online, by phone, or through a quick chat with our assistant.
            </p>

            <div className="mt-8 flex flex-col sm:flex-row items-start sm:items-center gap-3">
              <a
                href="#book"
                className="inline-flex items-center gap-2 reva-gradient hover:opacity-95 text-white font-semibold px-7 py-3.5 rounded-xl shadow-lg shadow-primary-600/20 transition-all hover:scale-[1.02]"
              >
                <CalendarCheck size={18} /> Book an appointment
              </a>
              <a
                href="tel:+15551234567"
                className="inline-flex items-center gap-2 bg-white border border-slate-300 hover:border-slate-400 text-slate-700 font-semibold px-7 py-3.5 rounded-xl transition-colors"
              >
                <Phone size={18} /> Call (555) 123-4567
              </a>
            </div>

            <p className="mt-5 text-sm text-slate-500 flex items-center gap-2">
              <CheckCircle2 size={15} className="text-primary-600" />
              Prefer to chat? Our assistant Reva is in the bottom-right corner.
            </p>
          </div>

          {/* Visual: clinic info card */}
          <div className="relative section-fade" style={{ animationDelay: '0.15s' }}>
            <div className="relative bg-gradient-to-br from-primary-50 to-white border border-primary-100 rounded-3xl p-8 shadow-xl shadow-primary-600/10">
              <div className="flex items-center gap-4">
                <div className="w-16 h-16 rounded-2xl reva-gradient flex items-center justify-center text-white">
                  <Stethoscope size={28} />
                </div>
                <div>
                  <div className="text-sm font-semibold text-primary-700">Reva Health Clinic</div>
                  <div className="text-xs text-slate-500">Family medicine · Pediatrics · Telehealth</div>
                </div>
              </div>

              <div className="mt-7 grid grid-cols-2 gap-3">
                {TRUST_BADGES.map((b) => (
                  <div key={b.label} className="flex items-center gap-2.5 bg-white border border-slate-200 rounded-xl px-3.5 py-3">
                    <b.icon size={16} className="text-primary-600 flex-shrink-0" />
                    <span className="text-xs font-medium text-slate-700 leading-tight">{b.label}</span>
                  </div>
                ))}
              </div>

              <div className="mt-7 flex items-center gap-3 p-4 bg-white border border-slate-200 rounded-2xl">
                <div className="flex -space-x-2">
                  {['SC', 'MP', 'PS'].map((i) => (
                    <div key={i} className="w-9 h-9 rounded-full bg-gradient-to-br from-primary-400 to-primary-600 border-2 border-white flex items-center justify-center text-white text-xs font-bold">
                      {i}
                    </div>
                  ))}
                </div>
                <div>
                  <div className="flex items-center gap-1 text-amber-500">
                    {[...Array(5)].map((_, i) => <Star key={i} size={13} fill="currentColor" />)}
                    <span className="ml-1.5 text-sm font-semibold text-slate-900">4.9</span>
                  </div>
                  <div className="text-xs text-slate-500">Loved by 2,400+ patients</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

function Services() {
  return (
    <section id="services" className="py-24 bg-slate-50 border-y border-slate-200">
      <div className="container mx-auto px-6">
        <div className="max-w-2xl mx-auto text-center">
          <span className="text-sm font-bold uppercase tracking-wider text-primary-600">Services</span>
          <h2 className="mt-3 text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
            Care for every stage of life
          </h2>
          <p className="mt-4 text-slate-600">
            From routine check-ups to specialized care, our clinicians are here when you need them.
          </p>
        </div>

        <div className="mt-14 grid sm:grid-cols-2 lg:grid-cols-3 gap-6">
          {SERVICES.map((s) => (
            <div
              key={s.title}
              className="group bg-white rounded-2xl border border-slate-200 p-7 hover:shadow-xl hover:-translate-y-1 hover:border-primary-200 transition-all duration-300"
            >
              <div className="w-12 h-12 rounded-xl flex items-center justify-center text-primary-600 bg-primary-50 group-hover:reva-gradient group-hover:text-white transition-all">
                <s.icon size={22} />
              </div>
              <h3 className="mt-5 text-lg font-bold text-slate-900">{s.title}</h3>
              <p className="mt-2 text-sm text-slate-600 leading-relaxed">{s.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

function HowToBook() {
  return (
    <section className="py-24">
      <div className="container mx-auto px-6">
        <div className="max-w-2xl mx-auto text-center">
          <span className="text-sm font-bold uppercase tracking-wider text-accent-600">How it works</span>
          <h2 className="mt-3 text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
            Booking takes less than a minute
          </h2>
          <p className="mt-4 text-slate-600">
            No phone trees, no waiting on hold. Just a few quick steps and you’re scheduled.
          </p>
        </div>

        <div className="mt-14 grid md:grid-cols-4 gap-5">
          {STEPS.map((s, i) => (
            <div key={s.step} className="relative">
              <div className="bg-white rounded-2xl border border-slate-200 p-6 h-full hover:border-primary-300 transition-colors">
                <div className="w-10 h-10 rounded-full reva-gradient text-white text-sm font-bold flex items-center justify-center">
                  {s.step}
                </div>
                <h3 className="mt-4 font-bold text-slate-900">{s.title}</h3>
                <p className="mt-1.5 text-sm text-slate-600 leading-relaxed">{s.desc}</p>
              </div>
              {i < STEPS.length - 1 && (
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

function Doctors() {
  return (
    <section id="doctors" className="py-24 bg-slate-50 border-y border-slate-200">
      <div className="container mx-auto px-6">
        <div className="max-w-2xl mx-auto text-center">
          <span className="text-sm font-bold uppercase tracking-wider text-primary-600">Our doctors</span>
          <h2 className="mt-3 text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
            Meet the people caring for you
          </h2>
          <p className="mt-4 text-slate-600">
            Board-certified clinicians who take the time to listen.
          </p>
        </div>

        <div className="mt-14 grid md:grid-cols-3 gap-6">
          {DOCTORS.map((d) => (
            <div key={d.name} className="bg-white rounded-2xl border border-slate-200 p-7 text-center hover:shadow-xl transition-shadow">
              <div className="w-24 h-24 mx-auto rounded-full reva-gradient flex items-center justify-center text-white text-2xl font-bold">
                {d.initials}
              </div>
              <h3 className="mt-5 text-lg font-bold text-slate-900">{d.name}</h3>
              <div className="mt-1 text-sm font-medium text-primary-600">{d.role}</div>
              <p className="mt-3 text-sm text-slate-600 leading-relaxed">{d.bio}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

function Insurance() {
  return (
    <section id="insurance" className="py-24">
      <div className="container mx-auto px-6">
        <div className="grid lg:grid-cols-2 gap-14 items-center">
          <div>
            <span className="text-sm font-bold uppercase tracking-wider text-primary-600">Insurance</span>
            <h2 className="mt-3 text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
              We accept most major plans
            </h2>
            <p className="mt-4 text-slate-600 leading-relaxed">
              In-network with most major insurers, plus affordable self-pay options.
              Not sure if we take your plan? Our assistant can check in seconds.
            </p>
            <div className="mt-7 space-y-3">
              {[
                'No surprise billing — transparent pricing upfront',
                'Self-pay rates available for uninsured patients',
                'HSA / FSA accepted',
              ].map((line) => (
                <div key={line} className="flex items-start gap-3">
                  <CheckCircle2 size={20} className="text-primary-600 flex-shrink-0 mt-0.5" />
                  <span className="text-sm text-slate-700">{line}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-3xl border border-slate-200 p-8 shadow-sm">
            <div className="text-sm font-semibold text-slate-500 mb-5">Plans we accept</div>
            <div className="grid grid-cols-2 gap-3">
              {INSURANCE.map((plan) => (
                <div
                  key={plan}
                  className="flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-xl px-4 py-3"
                >
                  <ShieldCheck size={16} className="text-primary-600 flex-shrink-0" />
                  <span className="text-sm font-medium text-slate-700">{plan}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

function Testimonials() {
  return (
    <section className="py-24 bg-slate-50 border-y border-slate-200">
      <div className="container mx-auto px-6">
        <div className="max-w-2xl mx-auto text-center">
          <span className="text-sm font-bold uppercase tracking-wider text-accent-600">Patient stories</span>
          <h2 className="mt-3 text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
            Trusted by thousands of patients
          </h2>
        </div>

        <div className="mt-14 grid md:grid-cols-3 gap-6">
          {TESTIMONIALS.map((t) => (
            <div key={t.name} className="bg-white rounded-2xl border border-slate-200 p-7 flex flex-col">
              <div className="flex items-center gap-1 text-amber-500">
                {[...Array(5)].map((_, i) => <Star key={i} size={15} fill="currentColor" />)}
              </div>
              <p className="mt-4 text-slate-700 leading-relaxed flex-1">&ldquo;{t.quote}&rdquo;</p>
              <div className="mt-6 flex items-center gap-3 pt-5 border-t border-slate-100">
                <div className="w-10 h-10 rounded-full bg-gradient-to-br from-primary-400 to-primary-600 flex items-center justify-center text-white text-sm font-bold">
                  {t.name.charAt(0)}
                </div>
                <div>
                  <div className="text-sm font-bold text-slate-900">{t.name}</div>
                  <div className="text-xs text-slate-500">{t.detail}</div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

function Visit() {
  return (
    <section id="visit" className="py-24">
      <div className="container mx-auto px-6">
        <div className="grid lg:grid-cols-3 gap-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-7">
            <div className="w-11 h-11 rounded-xl reva-gradient text-white flex items-center justify-center">
              <MapPin size={20} />
            </div>
            <h3 className="mt-5 font-bold text-slate-900">Visit us</h3>
            <p className="mt-2 text-sm text-slate-600 leading-relaxed">
              123 Wellness Avenue<br />
              Suite 200<br />
              San Francisco, CA 94103
            </p>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-7">
            <div className="w-11 h-11 rounded-xl reva-gradient text-white flex items-center justify-center">
              <Clock size={20} />
            </div>
            <h3 className="mt-5 font-bold text-slate-900">Hours</h3>
            <div className="mt-2 space-y-1.5 text-sm">
              {HOURS.map((h) => (
                <div key={h.day} className="flex justify-between text-slate-600">
                  <span>{h.day}</span>
                  <span className="font-medium text-slate-900">{h.time}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-7">
            <div className="w-11 h-11 rounded-xl reva-gradient text-white flex items-center justify-center">
              <Phone size={20} />
            </div>
            <h3 className="mt-5 font-bold text-slate-900">Contact</h3>
            <div className="mt-2 space-y-1.5 text-sm text-slate-600">
              <div>Main: <a href="tel:+15551234567" className="font-medium text-slate-900 hover:text-primary-700">(555) 123-4567</a></div>
              <div>After hours: <span className="font-medium text-slate-900">(555) 123-4568</span></div>
              <div>Email: <span className="font-medium text-slate-900">care@revahealth.com</span></div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

function BookSection({ onSlotSelect }: { onSlotSelect: (s: TimeSlot) => void }) {
  return (
    <section id="book" className="py-24 bg-gradient-to-b from-slate-50 to-white border-t border-slate-200">
      <div className="container mx-auto px-6">
        <div className="max-w-2xl mx-auto text-center">
          <span className="text-sm font-bold uppercase tracking-wider text-primary-600">Book online</span>
          <h2 className="mt-3 text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
            Find a time that works for you
          </h2>
          <p className="mt-4 text-slate-600">
            Pick a date below to see available openings — or chat with Reva in the
            bottom-right corner and book through conversation.
          </p>
        </div>

        <div className="mt-12 max-w-2xl mx-auto">
          <AvailabilityChecker onSlotSelect={onSlotSelect} />
        </div>

        <div className="mt-8 max-w-2xl mx-auto flex items-center justify-center gap-2 text-sm text-slate-500">
          <MessageSquare size={15} className="text-primary-600" />
          Need help choosing? Our assistant can recommend a visit type.
        </div>
      </div>
    </section>
  )
}

function Footer() {
  return (
    <footer className="bg-ink text-slate-400 py-14">
      <div className="container mx-auto px-6">
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-8">
          <div>
            <Lockup dark />
            <p className="mt-4 text-sm leading-relaxed">
              Compassionate, modern primary care for your whole family.
            </p>
          </div>
          <div>
            <div className="text-sm font-semibold text-white mb-3">Care</div>
            <ul className="space-y-2 text-sm">
              <li><a href="#services" className="hover:text-white transition-colors">Services</a></li>
              <li><a href="#doctors" className="hover:text-white transition-colors">Our doctors</a></li>
              <li><a href="#insurance" className="hover:text-white transition-colors">Insurance</a></li>
              <li><a href="#book" className="hover:text-white transition-colors">Book a visit</a></li>
            </ul>
          </div>
          <div>
            <div className="text-sm font-semibold text-white mb-3">Visit</div>
            <ul className="space-y-2 text-sm">
              <li>123 Wellness Avenue, Suite 200</li>
              <li>San Francisco, CA 94103</li>
              <li><a href="tel:+15551234567" className="hover:text-white transition-colors">(555) 123-4567</a></li>
            </ul>
          </div>
          <div>
            <div className="text-sm font-semibold text-white mb-3">In an emergency</div>
            <p className="text-sm leading-relaxed">
              If you’re experiencing a medical emergency, call <span className="text-white font-semibold">911</span> immediately.
            </p>
          </div>
        </div>
        <div className="mt-10 pt-6 border-t border-white/10 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-500">
          <div>© {new Date().getFullYear()} Reva Health Clinic. All rights reserved.</div>
          <div className="flex items-center gap-5">
            <a href="#" className="hover:text-white transition-colors">Privacy</a>
            <a href="#" className="hover:text-white transition-colors">Notice of Privacy Practices</a>
            <a href="#" className="hover:text-white transition-colors">Accessibility</a>
          </div>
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
      <Services />
      <HowToBook />
      <Doctors />
      <Insurance />
      <Testimonials />
      <Visit />
      <BookSection onSlotSelect={handleSlotSelect} />
      <Footer />
      <FloatingChatWidget ref={chatWidgetRef} />
    </main>
  )
}
