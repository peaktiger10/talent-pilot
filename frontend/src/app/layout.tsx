import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "才舵（TalentPilot）— AI 智能招聘工作台",
  description: "Human-in-the-loop 全流程智能招聘辅助工作台",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
