'use client';

import { ExpeditionsWorkspace } from '@/components/ExpeditionsDrawer';

export default function ExpeditionsPage() {
  return (
    <main className="min-h-screen bg-[#07080B] text-zinc-100">
      <ExpeditionsWorkspace standalone />
    </main>
  );
}
