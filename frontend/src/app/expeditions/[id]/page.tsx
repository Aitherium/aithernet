'use client';

import { useParams } from 'next/navigation';
import { ExpeditionsWorkspace } from '@/components/ExpeditionsDrawer';

export default function ExpeditionDetailPage() {
  const params = useParams();
  const id = typeof params?.id === 'string' ? params.id : Array.isArray(params?.id) ? params.id[0] : '';

  return (
    <main className="min-h-screen bg-[#07080B] text-zinc-100">
      <ExpeditionsWorkspace standalone initialExpeditionId={id} />
    </main>
  );
}
