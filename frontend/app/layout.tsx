import type { Metadata, Viewport } from 'next'
import { Inter } from 'next/font/google'
import './globals.css'

const inter = Inter({ subsets: ['latin'], variable: '--font-inter' })

const description =
  'Reva is an AI front desk for clinics — a conversational agent that books, reschedules, and cancels appointments and answers questions about services, hours, insurance, and policies.'

export const viewport: Viewport = {
  themeColor: '#0B93A6',
}

export const metadata: Metadata = {
  metadataBase: new URL('http://localhost:3000'),
  title: 'Reva — AI Front Desk for Clinics',
  description,
  manifest: '/manifest.webmanifest',
  icons: {
    icon: [
      { url: '/favicon.ico', sizes: 'any' },
      { url: '/favicon-32x32.png', type: 'image/png', sizes: '32x32' },
      { url: '/icon-192.png', type: 'image/png', sizes: '192x192' },
    ],
    apple: '/apple-touch-icon.png',
  },
  openGraph: {
    title: 'Reva — AI Front Desk for Clinics',
    description,
    type: 'website',
    images: [{ url: '/icon-512.png', alt: 'Reva — AI Front Desk logo' }],
  },
  twitter: {
    card: 'summary',
    title: 'Reva — AI Front Desk for Clinics',
    description,
    images: [{ url: '/icon-512.png', alt: 'Reva — AI Front Desk logo' }],
  },
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className={inter.variable}>
      <body className={inter.className}>{children}</body>
    </html>
  )
}
