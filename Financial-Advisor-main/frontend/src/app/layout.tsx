import type { Metadata } from 'next';
import './globals.css';
import { AuthProvider } from '@/contexts/AuthContext';
import { ThemeProvider } from '@/contexts/ThemeContext';

export const metadata: Metadata = {
  title: 'AI Financial OS — Personal & Business Finance Advisor',
  description:
    'Your intelligent AI-powered financial advisor for budgeting, investments, tax planning, accounting, and Financial Twin simulation.',
  keywords: 'personal finance, investment tracker, tax planning, AI financial advisor, India',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="light">
      <body className="font-sans antialiased">
        <ThemeProvider>
          <AuthProvider>
            {children}
          </AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
