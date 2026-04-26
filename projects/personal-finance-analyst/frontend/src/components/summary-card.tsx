type SummaryCardProps = {
  title: string;
  value: string;
  note: string;
};

export function SummaryCard({ title, value, note }: SummaryCardProps) {
  return (
    <article className="rounded-xl border border-slate-800 bg-slate-900 p-4">
      <h3 className="text-sm text-slate-400">{title}</h3>
      <p className="text-2xl font-semibold mt-1">{value}</p>
      <p className="text-xs text-slate-500 mt-2">{note}</p>
    </article>
  );
}
