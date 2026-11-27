"use client";

import type { CaseRow } from "@/lib/types";
import { CATEGORY, FLAG, OUTCOME, STATUS, label, when } from "@/lib/labels";
import { Badge } from "./ui";

function StatusBadge({ c }: { c: CaseRow }) {
  if (c.status === "cerrado") return <Badge tone="green">{label(OUTCOME, c.outcome)}</Badge>;
  if (c.status === "pendiente_revision") return <Badge tone="blue">{STATUS[c.status]}</Badge>;
  if (c.status === "error") return <Badge tone="red">Error</Badge>;
  return <Badge>{label(STATUS, c.status)}</Badge>;
}

export default function CaseList({
  cases,
  selected,
  onSelect,
}: {
  cases: CaseRow[];
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  if (cases.length === 0) {
    return <p className="p-6 text-center text-sm text-slate-500">No hay casos en esta vista.</p>;
  }
  return (
    <ul className="divide-y divide-slate-100">
      {cases.map((c) => (
        <li key={c.id}>
          <button
            onClick={() => onSelect(c.id)}
            className={`w-full px-4 py-3 text-left transition-colors hover:bg-slate-50 ${
              selected === c.id ? "bg-sky-50/70 hover:bg-sky-50" : ""
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <p className="truncate text-sm font-medium text-slate-900">{c.subject || "(sin asunto)"}</p>
              <span className="shrink-0 text-xs text-slate-500">{when(c.received_at)}</span>
            </div>
            <p className="truncate text-xs text-slate-500">{c.sender}</p>
            <div className="mt-1.5 flex flex-wrap items-center gap-1">
              <StatusBadge c={c} />
              {c.escalate && c.status !== "en_cola" && <Badge tone="red">Supervisor</Badge>}
              {c.category && <Badge tone="violet">{label(CATEGORY, c.category)}</Badge>}
              {c.flags.slice(0, 2).map((f) => (
                <Badge key={f} tone="amber">
                  {label(FLAG, f)}
                </Badge>
              ))}
              {c.flags.length > 2 && <Badge tone="amber">+{c.flags.length - 2}</Badge>}
            </div>
          </button>
        </li>
      ))}
    </ul>
  );
}
